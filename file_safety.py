"""共享的失败即停文件系统原语与只追加操作日志。
不提供 CLI、元数据匹配、启动时恢复或第三方依赖。
"""
import contextvars
import ctypes
import errno
import hashlib
import json
import os
import shutil
import stat
import sys
import time
import uuid
from pathlib import Path


class JournalError(OSError):
    """持久化/身份校验失败：记录器不得再执行任何变更操作。"""


class NativeRenameRefused(OSError):
    """内核改名在提交前被明确拒绝或句柄绑定不符（未发生变更）。"""
    def __init__(self, message='native rename refused', winerror=None):
        super().__init__(message)
        if winerror is not None:
            self.winerror = winerror


class NativeRenameUncertain(OSError):
    """内核改名可能已生效或提交后校验失败，必须停止并人工审核。"""
    def __init__(self, message='native rename outcome uncertain', winerror=None):
        super().__init__(message)
        if winerror is not None:
            self.winerror = winerror


_RENAME_EXPECTATION = contextvars.ContextVar('anime_renamer_rename_binding', default=None)


class JournalRecords(list):
    """兼容 list 的原始日志上下文；旧 JSON 记录格式保持可读。"""
    def __init__(self, values=(), journal_path=None):
        super().__init__(values)
        self.journal_path = Path(journal_path).absolute() if journal_path else None


def definite_native_refusal(error):
    # 超时/EIO/断连后，不要靠一次路径 stat 推断未提交。
    if isinstance(error, NativeRenameUncertain):
        return False
    if isinstance(error, NativeRenameRefused):
        return True
    windows = getattr(error, 'winerror', None)
    if windows is not None:
        return windows in {2, 3, 5, 17, 32, 33, 50, 80, 87, 145, 183}
    return error.errno in {errno.EEXIST, errno.EXDEV, errno.ENOTSUP, errno.ENOSYS,
                           errno.EINVAL, errno.ENOENT, errno.ENOTDIR,
                           errno.EACCES, errno.EPERM, errno.ENOTEMPTY}


def lexists(path):
    return os.path.lexists(path)


def no_links(path):
    p = Path(path).absolute()
    for part in [p, *p.parents]:
        try:
            s = part.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(s.st_mode) or getattr(s, 'st_file_attributes', 0) & 0x400:
            raise OSError('symlink/reparse path requires manual review: ' + str(part))


# Windows 句柄绑定改名：源句柄锁住对象、祖先目录句柄锁住路径链、内核不覆盖改名并前后校验。
_WIN_KERNEL32 = None
_WIN_INVALID_HANDLE = ctypes.c_void_p(-1).value
_WIN_DELETE = 0x00010000
_WIN_READ_DATA = 0x00000001
_WIN_READ_ATTRIBUTES = 0x00000080
_WIN_SYNCHRONIZE = 0x00100000
_WIN_SHARE_READ = 0x00000001
_WIN_SHARE_WRITE = 0x00000002
_WIN_SHARE_DELETE = 0x00000004
_WIN_OPEN_EXISTING = 3
_WIN_BACKUP_SEMANTICS = 0x02000000
_WIN_OPEN_REPARSE_POINT = 0x00200000
_WIN_ATTR_DIRECTORY = 0x00000010
_WIN_ATTR_REPARSE = 0x00000400
_WIN_FILE_RENAME_INFO = 3
_WIN_FILE_RENAME_INFO_EX = 22
_WIN_FILE_ID_INFO = 18
_WIN_HANDLE_EOF = 38
_WIN_DEFINITE_REFUSAL_CODES = {1, 2, 3, 5, 17, 32, 33, 50, 80, 87, 123, 145, 183, 1314}
_WIN_FIDINFO_UNSUPPORTED_CODES = {1, 50, 87}
_WIN_RENAME_EX_FALLBACK_CODES = {1, 50, 87}
_NATIVE_ID_FIELDS = ('backend', 'volume_id', 'file_id', 'is_dir')


class _WinFileTime(ctypes.Structure):
    _fields_ = [('dwLowDateTime', ctypes.c_uint32), ('dwHighDateTime', ctypes.c_uint32)]


class _WinByHandle(ctypes.Structure):
    _fields_ = [
        ('dwFileAttributes', ctypes.c_uint32),
        ('ftCreationTime', _WinFileTime),
        ('ftLastAccessTime', _WinFileTime),
        ('ftLastWriteTime', _WinFileTime),
        ('dwVolumeSerialNumber', ctypes.c_uint32),
        ('nFileSizeHigh', ctypes.c_uint32),
        ('nFileSizeLow', ctypes.c_uint32),
        ('nNumberOfLinks', ctypes.c_uint32),
        ('nFileIndexHigh', ctypes.c_uint32),
        ('nFileIndexLow', ctypes.c_uint32),
    ]


class _WinFileIdInfo(ctypes.Structure):
    _fields_ = [('VolumeSerialNumber', ctypes.c_uint64), ('FileId', ctypes.c_ubyte * 16)]


class _WinRenameInfo(ctypes.Structure):
    class _Flags(ctypes.Union):
        _fields_ = [('ReplaceIfExists', ctypes.c_ubyte), ('Flags', ctypes.c_uint32)]

    _anonymous_ = ('u',)
    _fields_ = [
        ('u', _Flags),
        ('RootDirectory', ctypes.c_void_p),
        ('FileNameLength', ctypes.c_uint32),
        ('FileName', ctypes.c_wchar * 1),
    ]


def _win_kernel32():
    global _WIN_KERNEL32
    if _WIN_KERNEL32 is None:
        if os.name != 'nt':
            raise OSError(errno.ENOTSUP, 'Windows handle rename unavailable; refused')
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.CreateFileW.argtypes = [
            ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
            ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
        ]
        api.CreateFileW.restype = ctypes.c_void_p
        api.CloseHandle.argtypes = [ctypes.c_void_p]
        api.CloseHandle.restype = ctypes.c_int
        api.GetFileInformationByHandle.argtypes = [ctypes.c_void_p, ctypes.POINTER(_WinByHandle)]
        api.GetFileInformationByHandle.restype = ctypes.c_int
        api.GetFileInformationByHandleEx.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        api.GetFileInformationByHandleEx.restype = ctypes.c_int
        api.SetFileInformationByHandle.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        api.SetFileInformationByHandle.restype = ctypes.c_int
        api.ReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32), ctypes.c_void_p]
        api.ReadFile.restype = ctypes.c_int
        api.SetFilePointerEx.argtypes = [ctypes.c_void_p, ctypes.c_longlong, ctypes.c_void_p, ctypes.c_uint32]
        api.SetFilePointerEx.restype = ctypes.c_int
        _WIN_KERNEL32 = api
    return _WIN_KERNEL32


def _win_refused(code, message):
    text = f'{message} (WinError {code})' if code else message
    return NativeRenameRefused(text, winerror=code)


def _win_uncertain(code, message):
    text = f'{message} (WinError {code})' if code else message
    return NativeRenameUncertain(text, winerror=code)


def _path_key(path):
    return os.path.normcase(os.path.abspath(str(path)))


def _win_api_path(path):
    text = str(Path(path).absolute())
    if text.startswith('\\\\?\\') or len(text) < 240:
        return text
    if text.startswith('\\\\'):
        return '\\\\?\\UNC\\' + text[2:]
    return '\\\\?\\' + text


def _win_ancestor_paths(path):
    p = Path(path).absolute()
    out = []
    cur = p.parent
    while True:
        out.append(cur)
        if cur.parent == cur:
            break
        cur = cur.parent
    return list(reversed(out))


def _win_handle(fd):
    import msvcrt
    return msvcrt.get_osfhandle(fd)


def _win_close_fds(fds):
    for fd in reversed(fds):
        try:
            os.close(fd)
        except OSError:
            pass


def _win_open_fd(path, access, share, flags):
    import msvcrt
    api = _win_kernel32()
    handle = api.CreateFileW(
        _win_api_path(path), access, share, None, _WIN_OPEN_EXISTING, flags, None
    )
    if not handle or handle == _WIN_INVALID_HANDLE:
        code = ctypes.get_last_error()
        raise _win_refused(code, f'CreateFileW failed for {path}')
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | getattr(os, 'O_BINARY', 0))
    except OSError as exc:
        try:
            api.CloseHandle(handle)
        except Exception:
            pass
        raise _win_refused(getattr(exc, 'winerror', None), f'open_osfhandle failed for {path}: {exc}') from exc
    return fd


class _WinIdentity:
    __slots__ = ('backend', 'volume_id', 'file_id', 'is_dir', 'reparse', 'size', 'mtime_ticks', 'attributes')

    def __init__(self, backend, volume_id, file_id, is_dir, reparse, size, mtime_ticks, attributes):
        self.backend = backend
        self.volume_id = int(volume_id)
        self.file_id = file_id
        self.is_dir = bool(is_dir)
        self.reparse = bool(reparse)
        self.size = int(size)
        self.mtime_ticks = int(mtime_ticks)
        self.attributes = int(attributes)

    def same_object(self, other):
        return (isinstance(other, _WinIdentity)
                and self.backend == other.backend and self.volume_id == other.volume_id
                and self.file_id == other.file_id and self.is_dir == other.is_dir)

    def record(self):
        return {'backend': self.backend, 'volume_id': self.volume_id,
                'file_id': self.file_id, 'is_dir': self.is_dir}


def _win_query_identity(handle):
    api = _win_kernel32()
    bhfi = _WinByHandle()
    if not api.GetFileInformationByHandle(handle, ctypes.byref(bhfi)):
        code = ctypes.get_last_error()
        raise _win_refused(code, 'GetFileInformationByHandle failed')
    attrs = int(bhfi.dwFileAttributes)
    size = (int(bhfi.nFileSizeHigh) << 32) | int(bhfi.nFileSizeLow)
    mtime = (int(bhfi.ftLastWriteTime.dwHighDateTime) << 32) | int(bhfi.ftLastWriteTime.dwLowDateTime)
    index = (int(bhfi.nFileIndexHigh) << 32) | int(bhfi.nFileIndexLow)
    fid = _WinFileIdInfo()
    ctypes.set_last_error(0)
    if api.GetFileInformationByHandleEx(handle, _WIN_FILE_ID_INFO, ctypes.byref(fid), ctypes.sizeof(fid)):
        backend = 'file_id_128'
        volume_id = int(fid.VolumeSerialNumber)
        file_id = bytes(fid.FileId).hex()
    else:
        code = ctypes.get_last_error()
        if code not in _WIN_FIDINFO_UNSUPPORTED_CODES:
            raise _win_refused(code, 'GetFileInformationByHandleEx(FileIdInfo) failed')
        backend = 'bhfi64'
        volume_id = int(bhfi.dwVolumeSerialNumber)
        file_id = f'{index:016x}'
    if not int(file_id, 16):
        raise _win_refused(0, 'filesystem provides zero file identity; refused')
    return _WinIdentity(backend, volume_id, file_id, bool(attrs & _WIN_ATTR_DIRECTORY),
                        bool(attrs & _WIN_ATTR_REPARSE), size, mtime, attrs)


def _win_handle_hash(handle):
    api = _win_kernel32()
    if not api.SetFilePointerEx(handle, 0, None, 0):
        raise _win_refused(ctypes.get_last_error(), 'SetFilePointerEx failed before hash')
    digest = hashlib.sha256()
    chunk = 1024 * 1024
    buffer = ctypes.create_string_buffer(chunk)
    read = ctypes.c_uint32()
    while True:
        if not api.ReadFile(handle, buffer, chunk, ctypes.byref(read), None):
            code = ctypes.get_last_error()
            if code == _WIN_HANDLE_EOF:
                break
            raise _win_refused(code, 'ReadFile failed during source hash')
        if read.value == 0:
            break
        digest.update(buffer.raw[:read.value])
    return digest.hexdigest()


def _valid_native_record(value):
    if not isinstance(value, dict):
        return False
    backend = value.get('backend')
    file_id = value.get('file_id')
    if backend not in ('file_id_128', 'bhfi64'):
        return False
    if type(value.get('volume_id')) is not int or type(value.get('is_dir')) is not bool:
        return False
    if not isinstance(file_id, str) or len(file_id) != (32 if backend == 'file_id_128' else 16):
        return False
    if any(c not in '0123456789abcdef' for c in file_id) or not int(file_id, 16):
        return False
    return True


def _same_native_record(left, right):
    return (_valid_native_record(left) and _valid_native_record(right)
            and all(left.get(key) == right.get(key) for key in _NATIVE_ID_FIELDS))


def _fstat_matches_token(st, token):
    if stat.S_ISDIR(st.st_mode):
        kind = 'dir'
    elif stat.S_ISREG(st.st_mode):
        kind = 'file'
    else:
        return False
    if not isinstance(token, dict) or token.get('type') != kind:
        return False
    if not st.st_ino or st.st_dev != token.get('dev') or st.st_ino != token.get('ino'):
        return False
    if kind == 'file':
        # Windows 下句柄 fstat 的 ctime 会随元数据变更时间戳变化，不能当作对象身份；
        # 文件内容由句柄重算哈希与计划值比对，大小和 mtime 另行核对。
        if st.st_size != token.get('size') or st.st_mtime_ns != token.get('mtime_ns'):
            return False
    return True


class _RenameBinding:
    __slots__ = ('src_key', 'dst_key', 'source', 'token', 'ancestors', 'ancestor_tokens')

    def __init__(self, src_key, dst_key, source, token, ancestors, ancestor_tokens):
        self.src_key, self.dst_key = src_key, dst_key
        self.source, self.token = source, token
        self.ancestors, self.ancestor_tokens = ancestors, ancestor_tokens


def _win_snapshot_ancestors(paths):
    fds, result, seen = [], {}, set()
    try:
        for ancestor in paths:
            key = _path_key(ancestor)
            if key in seen:
                continue
            seen.add(key)
            fd = _win_open_fd(
                ancestor, _WIN_READ_DATA | _WIN_READ_ATTRIBUTES | _WIN_SYNCHRONIZE,
                _WIN_SHARE_READ | _WIN_SHARE_WRITE | _WIN_SHARE_DELETE,
                _WIN_BACKUP_SEMANTICS | _WIN_OPEN_REPARSE_POINT,
            )
            fds.append(fd)
            ident = _win_query_identity(_win_handle(fd))
            st = os.fstat(fd)
            if ident.reparse or not ident.is_dir or not stat.S_ISDIR(st.st_mode):
                raise _win_refused(0, f'reparse/non-directory ancestor refused: {ancestor}')
            result[key] = (ident, (int(st.st_dev), int(st.st_ino)))
        return result
    finally:
        _win_close_fds(fds)


def _capture_source_native(src, token):
    src = Path(src).absolute()
    fd = _win_open_fd(
        src, _WIN_READ_DATA | _WIN_READ_ATTRIBUTES | _WIN_SYNCHRONIZE,
        _WIN_SHARE_READ | _WIN_SHARE_WRITE | _WIN_SHARE_DELETE,
        _WIN_BACKUP_SEMANTICS | _WIN_OPEN_REPARSE_POINT,
    )
    try:
        ident = _win_query_identity(_win_handle(fd))
        st = os.fstat(fd)
        if ident.reparse or not _fstat_matches_token(st, token):
            raise _win_refused(0, f'source identity changed before rename: {src}')
        if ident.is_dir != stat.S_ISDIR(st.st_mode):
            raise _win_refused(0, f'source type changed before rename: {src}')
        if not ident.is_dir and not isinstance(token.get('hash'), str):
            raise _win_refused(0, f'source hash evidence missing; handle binding refused: {src}')
        return ident
    finally:
        os.close(fd)


def _capture_destination_anchor(src, dst, expected_source_ancestors):
    if os.name != 'nt':
        return None
    dst_parent_key = _path_key(Path(dst).parent)
    covered = set()
    for item in expected_source_ancestors or []:
        if isinstance(item, dict) and isinstance(item.get('path'), str) and item.get('path'):
            covered.add(_path_key(item['path']))
    if dst_parent_key in covered:
        return None
    try:
        return _win_snapshot_ancestors(_win_ancestor_paths(dst))
    except NativeRenameRefused as exc:
        if getattr(exc, 'winerror', None) in {2, 3}:
            return None
        raise


def _capture_rename_binding(src, dst, token, *, expected_ancestors=None, source_native=None, dst_anchor=None):
    src, dst = Path(src).absolute(), Path(dst).absolute()
    if not isinstance(token, dict) or _path_key(src) == _path_key(dst):
        raise _win_refused(0, 'invalid source token or same source/destination path; refused')
    fd = _win_open_fd(
        src, _WIN_READ_DATA | _WIN_READ_ATTRIBUTES | _WIN_SYNCHRONIZE,
        _WIN_SHARE_READ | _WIN_SHARE_WRITE | _WIN_SHARE_DELETE,
        _WIN_BACKUP_SEMANTICS | _WIN_OPEN_REPARSE_POINT,
    )
    try:
        ident = _win_query_identity(_win_handle(fd))
        st = os.fstat(fd)
        if ident.reparse or not _fstat_matches_token(st, token):
            raise _win_refused(0, f'source handle identity/token mismatch: {src}')
        if ident.is_dir != stat.S_ISDIR(st.st_mode):
            raise _win_refused(0, f'source type mismatch: {src}')
        if not ident.is_dir and not isinstance(token.get('hash'), str):
            raise _win_refused(0, f'source hash evidence missing; handle binding refused: {src}')
        if source_native is not None and not ident.same_object(source_native):
            raise _win_refused(0, f'source native identity changed before rename: {src}')
    finally:
        os.close(fd)
    snapshot = _win_snapshot_ancestors(_win_ancestor_paths(src) + _win_ancestor_paths(dst))
    ancestors = {key: value[0] for key, value in snapshot.items()}
    ancestor_tokens = {key: value[1] for key, value in snapshot.items()}
    for item in expected_ancestors or []:
        if not isinstance(item, dict) or not isinstance(item.get('path'), str) or not item.get('path'):
            raise _win_refused(0, 'invalid expected ancestor token; refused')
        key = _path_key(item['path'])
        if (item.get('type') != 'dir' or key not in ancestor_tokens
                or ancestor_tokens[key] != (item.get('dev'), item.get('ino'))):
            raise _win_refused(0, f'source ancestor identity changed: {item.get("path")}')
    if dst_anchor:
        for key, (a_ident, a_token) in dst_anchor.items():
            if (key not in ancestors or not ancestors[key].same_object(a_ident)
                    or ancestor_tokens[key] != a_token):
                raise _win_refused(0, 'destination ancestor identity changed before rename')
    if _path_key(dst.parent) not in ancestors:
        raise _win_refused(0, f'destination parent not bound: {dst.parent}')
    return _RenameBinding(_path_key(src), _path_key(dst), ident, dict(token), ancestors, ancestor_tokens)


def _path_native_identity_record(path):
    if os.name != 'nt':
        return None
    path = Path(path).absolute()
    fd = _win_open_fd(
        path, _WIN_READ_ATTRIBUTES | _WIN_SYNCHRONIZE,
        _WIN_SHARE_READ | _WIN_SHARE_WRITE | _WIN_SHARE_DELETE,
        _WIN_BACKUP_SEMANTICS | _WIN_OPEN_REPARSE_POINT,
    )
    try:
        ident = _win_query_identity(_win_handle(fd))
        if ident.reparse:
            raise _win_refused(0, f'reparse point refused: {path}')
        return ident.record()
    finally:
        os.close(fd)


def _native_result_record(move_result, dst):
    if isinstance(move_result, dict):
        for key in ('dest_native_identity', 'native_identity'):
            if _valid_native_record(move_result.get(key)):
                return move_result.get(key)
    return _path_native_identity_record(dst)


def _execute_handle_rename(src, dst, binding):
    src, dst = Path(src).absolute(), Path(dst).absolute()
    if not isinstance(binding, _RenameBinding):
        raise _win_refused(0, 'missing handle binding; refused')
    if binding.src_key != _path_key(src) or binding.dst_key != _path_key(dst):
        raise _win_refused(0, 'handle binding path mismatch; refused')
    if binding.src_key == binding.dst_key:
        raise _win_refused(0, 'source and destination are the same path; refused')
    fds = []
    kernel_attempted = False
    completed = False
    try:
        ancestor_fds = {}
        seen = set()
        for ancestor in _win_ancestor_paths(src) + _win_ancestor_paths(dst):
            key = _path_key(ancestor)
            if key in seen:
                continue
            seen.add(key)
            fd = _win_open_fd(
                ancestor, _WIN_READ_DATA | _WIN_READ_ATTRIBUTES | _WIN_SYNCHRONIZE,
                _WIN_SHARE_READ | _WIN_SHARE_WRITE,
                _WIN_BACKUP_SEMANTICS | _WIN_OPEN_REPARSE_POINT,
            )
            fds.append(fd)
            ident = _win_query_identity(_win_handle(fd))
            want = binding.ancestors.get(key)
            if ident.reparse or not ident.is_dir or want is None or not ident.same_object(want):
                raise _win_refused(0, f'ancestor identity changed: {ancestor}')
            st = os.fstat(fd)
            if (not stat.S_ISDIR(st.st_mode)
                    or binding.ancestor_tokens.get(key) != (int(st.st_dev), int(st.st_ino))):
                raise _win_refused(0, f'ancestor token changed: {ancestor}')
            ancestor_fds[key] = fd
        if _path_key(dst.parent) not in ancestor_fds:
            raise _win_refused(0, f'destination parent not bound: {dst.parent}')

        sfd = _win_open_fd(
            src, _WIN_DELETE | _WIN_READ_DATA | _WIN_READ_ATTRIBUTES | _WIN_SYNCHRONIZE,
            _WIN_SHARE_READ, _WIN_BACKUP_SEMANTICS | _WIN_OPEN_REPARSE_POINT,
        )
        fds.append(sfd)
        sh = _win_handle(sfd)
        actual = _win_query_identity(sh)
        if actual.reparse:
            raise _win_refused(0, f'reparse source refused: {src}')
        if not actual.same_object(binding.source):
            raise _win_refused(0, f'source handle identity changed: {src}')
        sst = os.fstat(sfd)
        if actual.is_dir != stat.S_ISDIR(sst.st_mode) or not _fstat_matches_token(sst, binding.token):
            raise _win_refused(0, f'source handle token changed: {src}')
        if not actual.is_dir:
            expected_hash = binding.token.get('hash')
            if not isinstance(expected_hash, str) or _win_handle_hash(sh) != expected_hash:
                raise _win_refused(0, f'source content hash changed: {src}')
        elif binding.token.get('type') != 'dir':
            raise _win_refused(0, f'source directory token mismatch: {src}')

        dst_api = _win_api_path(dst)
        name_bytes = dst_api.encode('utf-16-le')
        offset = _WinRenameInfo.FileName.offset
        errors, method = [], None
        for use_ex in (True, False):
            total = ctypes.sizeof(_WinRenameInfo) + len(name_bytes)
            buffer = ctypes.create_string_buffer(total)
            info = _WinRenameInfo.from_buffer(buffer)
            if use_ex:
                info.u.Flags = 0
            else:
                info.u.ReplaceIfExists = 0
            info.RootDirectory = None
            info.FileNameLength = len(name_bytes)
            ctypes.memmove(ctypes.addressof(buffer) + offset, name_bytes, len(name_bytes))
            ctypes.set_last_error(0)
            kernel_attempted = True
            ok = _win_kernel32().SetFileInformationByHandle(
                sh, _WIN_FILE_RENAME_INFO_EX if use_ex else _WIN_FILE_RENAME_INFO, buffer, total
            )
            if ok:
                completed = True
                method = 'FileRenameInfoEx' if use_ex else 'FileRenameInfo'
                break
            code = ctypes.get_last_error()
            errors.append(code)
            if use_ex and code in _WIN_RENAME_EX_FALLBACK_CODES:
                continue
            break
        if not completed:
            code = errors[-1] if errors else 0
            if code in _WIN_DEFINITE_REFUSAL_CODES:
                raise _win_refused(code, 'SetFileInformationByHandle refused')
            raise _win_uncertain(code, 'SetFileInformationByHandle outcome uncertain')

        after = _win_query_identity(sh)
        if not after.same_object(actual) or after.is_dir != actual.is_dir:
            raise NativeRenameUncertain('source handle identity changed after rename')
        ast = os.fstat(sfd)
        if ast.st_dev != sst.st_dev or ast.st_ino != sst.st_ino:
            raise NativeRenameUncertain('source handle token changed after rename')
        dfd = _win_open_fd(
            dst, _WIN_READ_ATTRIBUTES | _WIN_SYNCHRONIZE,
            _WIN_SHARE_READ | _WIN_SHARE_WRITE | _WIN_SHARE_DELETE,
            _WIN_BACKUP_SEMANTICS | _WIN_OPEN_REPARSE_POINT,
        )
        fds.append(dfd)
        dest_ident = _win_query_identity(_win_handle(dfd))
        dst_st = os.fstat(dfd)
        if not dest_ident.same_object(actual) or dest_ident.is_dir != actual.is_dir:
            raise NativeRenameUncertain('destination path does not resolve to the opened source object')
        if dst_st.st_dev != sst.st_dev or dst_st.st_ino != sst.st_ino:
            raise NativeRenameUncertain('destination token does not match source object')
        if lexists(src):
            raise NativeRenameUncertain('source path still exists after handle rename')
        record = actual.record()
        return {'method': method, 'native_identity': record,
                'source_native_identity': record, 'dest_native_identity': dest_ident.record()}
    except (NativeRenameRefused, NativeRenameUncertain):
        raise
    except OSError as exc:
        if completed:
            raise NativeRenameUncertain(f'post-rename verification failed: {exc}',
                                        winerror=getattr(exc, 'winerror', None)) from exc
        if kernel_attempted:
            raise NativeRenameUncertain(f'rename outcome uncertain: {exc}',
                                        winerror=getattr(exc, 'winerror', None)) from exc
        raise _win_refused(getattr(exc, 'winerror', None), f'handle-bound rename refused: {exc}') from exc
    finally:
        _win_close_fds(fds)


# Linux fd 绑定改名：目录 fd 链绑定祖先 + 源/临时 fd 身份哈希 + renameat2 不覆盖 + 前后读回校验。
_LINUX_RENAME_NOREPLACE = 1
_LINUX_O_PATH = getattr(os, 'O_PATH', 0o10000000)
_LINUX_O_DIRECTORY = getattr(os, 'O_DIRECTORY', 0)
_LINUX_O_NOFOLLOW = getattr(os, 'O_NOFOLLOW', 0)
_LINUX_O_CLOEXEC = getattr(os, 'O_CLOEXEC', 0)
_LINUX_O_NONBLOCK = getattr(os, 'O_NONBLOCK', 0)
_LINUX_SYS_RENAMEAT2 = {
    'x86_64': 316, 'amd64': 316, 'aarch64': 276, 'arm64': 276,
    'riscv64': 276, 'i386': 353, 'i686': 353, 'armv7l': 382, 'armv6l': 382,
}
_LINUX_LIBC = None
_LINUX_RENAMEAT2_FN = None
_LINUX_RENAMEAT2_INIT = False
_LINUX_DEFINITE_REFUSAL_ERRNOS = {
    errno.EEXIST, errno.EXDEV, errno.EINVAL, errno.ENOSYS,
    errno.ENOTSUP, getattr(errno, 'EOPNOTSUPP', errno.ENOTSUP),
    errno.EACCES, errno.EPERM, errno.ENOENT, errno.ENOTDIR,
    errno.EISDIR, errno.ENOTEMPTY, errno.EBUSY, errno.EROFS,
    errno.ENAMETOOLONG, errno.EMLINK,
}


def _linux_errno_name(code):
    return errno.errorcode.get(code, str(code))


def _linux_refused(message, err=None):
    if err is not None:
        message = f'{message} (errno {_linux_errno_name(err)})'
    return NativeRenameRefused(message)


def _linux_libc():
    global _LINUX_LIBC
    if _LINUX_LIBC is None:
        if not sys.platform.startswith('linux'):
            raise _linux_refused('Linux fd-bound rename unavailable')
        _LINUX_LIBC = ctypes.CDLL(None, use_errno=True)
    return _LINUX_LIBC


def _linux_renameat2_fn():
    global _LINUX_RENAMEAT2_FN, _LINUX_RENAMEAT2_INIT
    if not _LINUX_RENAMEAT2_INIT:
        fn = getattr(_linux_libc(), 'renameat2', None)
        if fn is not None:
            fn.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
            fn.restype = ctypes.c_int
        _LINUX_RENAMEAT2_FN = fn
        _LINUX_RENAMEAT2_INIT = True
    return _LINUX_RENAMEAT2_FN


def _linux_call_renameat2(old_fd, old_name, new_fd, new_name):
    """调用绑定父目录 fd 的 renameat2(RENAME_NOREPLACE)；无安全回退，返回 (rc, errno)。"""
    b1 = old_name if isinstance(old_name, bytes) else os.fsencode(old_name)
    b2 = new_name if isinstance(new_name, bytes) else os.fsencode(new_name)
    last_err = errno.ENOSYS
    fn = _linux_renameat2_fn()
    if fn is not None:
        ctypes.set_errno(0)
        rc = int(fn(old_fd, b1, new_fd, b2, _LINUX_RENAME_NOREPLACE))
        if rc == 0:
            return 0, 0
        last_err = ctypes.get_errno() or errno.EIO
        if last_err != errno.ENOSYS:
            return -1, last_err
    try:
        machine = os.uname().machine.lower()
    except (AttributeError, OSError):
        machine = ''
    nr = _LINUX_SYS_RENAMEAT2.get(machine)
    syscall = getattr(_linux_libc(), 'syscall', None)
    if nr is None or syscall is None:
        return -1, last_err or errno.ENOSYS
    syscall.restype = ctypes.c_long
    ctypes.set_errno(0)
    rc = int(syscall(ctypes.c_long(nr), ctypes.c_int(old_fd), ctypes.c_char_p(b1),
                     ctypes.c_int(new_fd), ctypes.c_char_p(b2),
                     ctypes.c_uint(_LINUX_RENAME_NOREPLACE)))
    if rc == 0:
        return 0, 0
    return -1, ctypes.get_errno() or errno.EIO


def _linux_close_fds(fds):
    for fd in reversed(list(fds)):
        try:
            os.close(fd)
        except OSError:
            pass


def _linux_abs_text(path):
    text = os.path.abspath(os.fspath(path))
    if not text.startswith('/'):
        raise ValueError('not an absolute Linux path')
    if text.startswith('//'):
        raise ValueError('double leading slash refused')
    return text


def _linux_dir_components(dir_path):
    text = _linux_abs_text(dir_path)
    if text == '/':
        return text, []
    parts = Path(text).parts
    if not parts or parts[0] != '/':
        raise ValueError('invalid Linux directory path')
    comps = []
    for part in parts[1:]:
        if part in ('', '/', '.', '..'):
            raise ValueError('invalid Linux path component')
        raw = os.fsencode(part)
        if not raw or raw in (b'.', b'..') or b'/' in raw or b'\x00' in raw:
            raise ValueError('invalid Linux path component')
        comps.append((part, raw))
    return text, comps


def _linux_split_parent(path):
    text = _linux_abs_text(path)
    if text == '/':
        raise ValueError('root path refused')
    parent, name = os.path.split(text)
    parent = parent or '/'
    if not name or name in ('.', '..'):
        raise ValueError('invalid Linux basename')
    raw = os.fsencode(name)
    if b'/' in raw or b'\x00' in raw:
        raise ValueError('invalid Linux basename')
    return parent, name, raw


def _linux_open_dir_chain(dir_path):
    text, comps = _linux_dir_components(dir_path)
    if not _LINUX_O_PATH or not _LINUX_O_DIRECTORY or not _LINUX_O_NOFOLLOW:
        raise _linux_refused('O_PATH/O_DIRECTORY/O_NOFOLLOW unavailable; refused')
    flags = _LINUX_O_PATH | _LINUX_O_DIRECTORY | _LINUX_O_NOFOLLOW | _LINUX_O_CLOEXEC
    fds, chain = [], []
    try:
        root_fd = os.open('/', flags)
        fds.append(root_fd)
        st = os.fstat(root_fd)
        if not stat.S_ISDIR(st.st_mode) or not st.st_ino:
            raise _linux_refused('root directory is not verifiable')
        chain.append({'path': '/', 'dev': int(st.st_dev), 'ino': int(st.st_ino)})
        cur = '/'
        for name, raw in comps:
            fd = os.open(raw, flags, dir_fd=fds[-1])
            fds.append(fd)
            st = os.fstat(fd)
            cur = cur.rstrip('/') + '/' + name
            if not stat.S_ISDIR(st.st_mode) or not st.st_ino:
                raise _linux_refused(f'ancestor is not verifiable directory: {cur}')
            chain.append({'path': cur, 'dev': int(st.st_dev), 'ino': int(st.st_ino)})
        return fds, chain
    except OSError:
        _linux_close_fds(fds)
        raise
    except Exception:
        _linux_close_fds(fds)
        raise


def _linux_chain_pairs(items):
    if not isinstance(items, list):
        raise _linux_refused('invalid ancestor chain token; refused')
    pairs = {}
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get('path'), str) or not item.get('path'):
            raise _linux_refused('invalid ancestor token; refused')
        if 'type' in item and item.get('type') != 'dir':
            raise _linux_refused('invalid ancestor type; refused')
        key = _path_key(item['path'])
        dev, ino = item.get('dev'), item.get('ino')
        if type(dev) is not int or type(ino) is not int or ino <= 0 or dev < 0:
            raise _linux_refused('invalid ancestor identity; refused')
        if key in pairs:
            raise _linux_refused('duplicate ancestor token; refused')
        pairs[key] = (dev, ino)
    return pairs


def _linux_verify_source_ancestors(chain, expected_ancestors):
    if expected_ancestors is None:
        return
    actual = _linux_chain_pairs(chain)
    expected = _linux_chain_pairs(expected_ancestors)
    for key, value in expected.items():
        if actual.get(key) != value:
            raise _linux_refused(f'source ancestor identity changed: {key}')


def _linux_verify_chain_equal(chain, expected_chain, label):
    if _linux_chain_pairs(chain) != _linux_chain_pairs(expected_chain):
        raise _linux_refused(f'{label} ancestor identity changed before rename')


class _LinuxIdentity:
    __slots__ = ('dev', 'ino', 'is_dir', 'is_reg')

    def __init__(self, st):
        self.dev = int(st.st_dev)
        self.ino = int(st.st_ino)
        self.is_dir = stat.S_ISDIR(st.st_mode)
        self.is_reg = stat.S_ISREG(st.st_mode)

    def same_object(self, other):
        return (isinstance(other, _LinuxIdentity)
                and self.dev == other.dev and self.ino == other.ino
                and self.is_dir == other.is_dir and self.is_reg == other.is_reg)


class _LinuxBinding:
    __slots__ = ('src_key', 'dst_key', 'source', 'token', 'src_chain', 'dst_chain')

    def __init__(self, src_key, dst_key, source, token, src_chain, dst_chain):
        self.src_key, self.dst_key = src_key, dst_key
        self.source, self.token = source, token
        self.src_chain, self.dst_chain = src_chain, dst_chain


def _linux_hash_fd(fd):
    os.lseek(fd, 0, os.SEEK_SET)
    digest = hashlib.sha256()
    while True:
        try:
            chunk = os.read(fd, 1024 * 1024)
        except InterruptedError:
            continue
        if not chunk:
            break
        digest.update(chunk)
    return digest.hexdigest()


def _linux_open_source(parent_fd, name, token):
    if not isinstance(token, dict):
        raise _linux_refused('invalid source token; refused')
    opath = os.open(name, _LINUX_O_PATH | _LINUX_O_NOFOLLOW | _LINUX_O_CLOEXEC, dir_fd=parent_fd)
    data = None
    try:
        st = os.fstat(opath)
        if stat.S_ISLNK(st.st_mode) or not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
            raise _linux_refused(f'symlink/unsupported source refused: {os.fsdecode(name)}')
        if not _fstat_matches_token(st, token):
            raise _linux_refused(f'source identity/token mismatch: {os.fsdecode(name)}')
        if stat.S_ISDIR(st.st_mode):
            if token.get('type') != 'dir':
                raise _linux_refused('source directory token mismatch; refused')
            return opath, None, _LinuxIdentity(st)
        if not isinstance(token.get('hash'), str):
            raise _linux_refused(f'source hash evidence missing; handle binding refused: {os.fsdecode(name)}')
        data = os.open(name, os.O_RDONLY | _LINUX_O_NOFOLLOW | _LINUX_O_NONBLOCK | _LINUX_O_CLOEXEC,
                       dir_fd=parent_fd)
        dst = os.fstat(data)
        if (not stat.S_ISREG(dst.st_mode) or int(dst.st_dev) != int(st.st_dev)
                or int(dst.st_ino) != int(st.st_ino) or not _fstat_matches_token(dst, token)):
            raise _linux_refused(f'source changed before fd hash: {os.fsdecode(name)}')
        digest = _linux_hash_fd(data)
        after = os.fstat(data)
        if ((int(after.st_dev), int(after.st_ino), int(after.st_size), int(after.st_mtime_ns))
                != (int(st.st_dev), int(st.st_ino), int(st.st_size), int(st.st_mtime_ns))
                or digest != token.get('hash')):
            raise _linux_refused(f'source content changed or hash mismatch: {os.fsdecode(name)}')
        return opath, data, _LinuxIdentity(after)
    except Exception:
        if data is not None:
            try: os.close(data)
            except OSError: pass
        try: os.close(opath)
        except OSError: pass
        raise


def _linux_capture_destination_anchor(src, dst, expected_source_ancestors=None):
    if not sys.platform.startswith('linux'):
        return None
    try:
        parent_text, _, _ = _linux_split_parent(dst)
        fds, chain = _linux_open_dir_chain(parent_text)
        _linux_close_fds(fds)
        return chain
    except (NativeRenameRefused, NativeRenameUncertain):
        raise
    except ValueError as exc:
        raise _linux_refused(f'linux destination path refused: {exc}') from exc
    except OSError as exc:
        if exc.errno in (errno.ENOENT, errno.ENOTDIR):
            return None
        raise _linux_refused(f'linux destination ancestor anchor refused: {exc}') from exc


def _linux_capture_binding(src, dst, token, *, expected_ancestors=None, dst_anchor=None):
    src, dst = Path(src).absolute(), Path(dst).absolute()
    if not isinstance(token, dict) or _path_key(src) == _path_key(dst):
        raise _linux_refused('invalid source token or same source/destination path; refused')
    src_fds, dst_fds, source_fds = [], [], []
    try:
        src_parent_text, src_name, src_raw = _linux_split_parent(src)
        dst_parent_text, dst_name, dst_raw = _linux_split_parent(dst)
        src_fds, src_chain = _linux_open_dir_chain(src_parent_text)
        dst_fds, dst_chain = _linux_open_dir_chain(dst_parent_text)
        _linux_verify_source_ancestors(src_chain, expected_ancestors)
        if dst_anchor is not None:
            _linux_verify_chain_equal(dst_chain, dst_anchor, 'destination')
        opath, data, ident = _linux_open_source(src_fds[-1], src_raw, token)
        source_fds.extend(fd for fd in (opath, data) if fd is not None)
        return _LinuxBinding(
            _path_key(src), _path_key(dst), ident, dict(token),
            [dict(x) for x in src_chain], [dict(x) for x in dst_chain],
        )
    except (NativeRenameRefused, NativeRenameUncertain):
        raise
    except ValueError as exc:
        raise _linux_refused(f'invalid Linux path; refused: {exc}') from exc
    except OSError as exc:
        raise _linux_refused(f'Linux fd binding refused: {exc}') from exc
    finally:
        _linux_close_fds(source_fds)
        _linux_close_fds(dst_fds)
        _linux_close_fds(src_fds)


def _linux_error_verifies_no_mutation(src_parent_fd, src_name, binding, err):
    if err not in _LINUX_DEFINITE_REFUSAL_ERRNOS:
        return False
    try:
        st = os.stat(src_name, dir_fd=src_parent_fd, follow_symlinks=False)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode) or not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
        return False
    if (int(st.st_dev), int(st.st_ino)) != (binding.source.dev, binding.source.ino):
        return False
    return stat.S_ISDIR(st.st_mode) == binding.source.is_dir


def _linux_execute_rename(src, dst, binding):
    src, dst = Path(src).absolute(), Path(dst).absolute()
    if not isinstance(binding, _LinuxBinding):
        raise _linux_refused('missing Linux binding; refused')
    if binding.src_key != _path_key(src) or binding.dst_key != _path_key(dst):
        raise _linux_refused('Linux binding path mismatch; refused')
    if binding.src_key == binding.dst_key:
        raise _linux_refused('source and destination are the same path; refused')
    try:
        src_parent_text, src_name, src_raw = _linux_split_parent(src)
        dst_parent_text, dst_name, dst_raw = _linux_split_parent(dst)
    except ValueError as exc:
        raise _linux_refused(f'invalid Linux path; refused: {exc}') from exc
    fds, source_fds = [], []
    kernel_attempted = False
    completed = False
    try:
        src_fds, src_chain = _linux_open_dir_chain(src_parent_text)
        fds.extend(src_fds)
        dst_fds, dst_chain = _linux_open_dir_chain(dst_parent_text)
        fds.extend(dst_fds)
        _linux_verify_chain_equal(src_chain, binding.src_chain, 'source')
        _linux_verify_chain_equal(dst_chain, binding.dst_chain, 'destination')
        src_parent_fd, dst_parent_fd = src_fds[-1], dst_fds[-1]
        opath, data, ident = _linux_open_source(src_parent_fd, src_raw, binding.token)
        source_fds.extend(fd for fd in (opath, data) if fd is not None)
        if not ident.same_object(binding.source):
            raise _linux_refused(f'source native identity changed before rename: {src}')
        try:
            near = os.stat(src_raw, dir_fd=src_parent_fd, follow_symlinks=False)
        except OSError as exc:
            raise _linux_refused(f'source entry missing/changed before rename: {exc}') from exc
        if (stat.S_ISLNK(near.st_mode)
                or not (stat.S_ISREG(near.st_mode) or stat.S_ISDIR(near.st_mode))
                or (int(near.st_dev), int(near.st_ino)) != (binding.source.dev, binding.source.ino)):
            raise _linux_refused(f'source basename changed at rename boundary: {src}')
        kernel_attempted = True
        rc, err = _linux_call_renameat2(src_parent_fd, src_raw, dst_parent_fd, dst_raw)
        if rc != 0:
            if _linux_error_verifies_no_mutation(src_parent_fd, src_raw, binding, err):
                message = f'renameat2(RENAME_NOREPLACE) refused; errno {_linux_errno_name(err)}'
                if err in (errno.EINVAL, errno.ENOSYS, errno.ENOTSUP,
                           getattr(errno, 'EOPNOTSUPP', errno.ENOTSUP)):
                    message += '; filesystem/kernel does not support no-replace rename (no fallback)'
                raise NativeRenameRefused(message)
            raise NativeRenameUncertain(
                f'Linux renameat2 outcome uncertain (errno {_linux_errno_name(err)}); manual review required')
        completed = True
        try:
            dest_fd = os.open(dst_raw, _LINUX_O_PATH | _LINUX_O_NOFOLLOW | _LINUX_O_CLOEXEC, dir_fd=dst_parent_fd)
        except OSError as exc:
            raise NativeRenameUncertain(f'destination open failed after rename: {exc}') from exc
        fds.append(dest_fd)
        dst_st = os.fstat(dest_fd)
        if (stat.S_ISLNK(dst_st.st_mode)
                or (int(dst_st.st_dev), int(dst_st.st_ino), stat.S_ISDIR(dst_st.st_mode))
                != (binding.source.dev, binding.source.ino, binding.source.is_dir)):
            raise NativeRenameUncertain('destination path does not resolve to the bound source object')
        try:
            st_src_after = os.stat(src_raw, dir_fd=src_parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            st_src_after = None
        except OSError as exc:
            raise NativeRenameUncertain(f'source entry check failed after rename: {exc}') from exc
        if st_src_after is not None:
            raise NativeRenameUncertain('source path still exists after fd-bound rename')
        opath_st = os.fstat(opath)
        if (int(opath_st.st_dev), int(opath_st.st_ino)) != (binding.source.dev, binding.source.ino):
            raise NativeRenameUncertain('source fd identity changed after rename')
        if binding.source.is_reg:
            if data is None:
                raise NativeRenameUncertain('source data fd missing after rename')
            data_st = os.fstat(data)
            if (not stat.S_ISREG(data_st.st_mode) or int(data_st.st_dev) != binding.source.dev
                    or int(data_st.st_ino) != binding.source.ino
                    or int(data_st.st_size) != binding.token.get('size')
                    or _linux_hash_fd(data) != binding.token.get('hash')):
                raise NativeRenameUncertain('source content size/hash changed after rename')
        try:
            chk_src_fds, chk_src_chain = _linux_open_dir_chain(src_parent_text)
            _linux_close_fds(chk_src_fds)
            chk_dst_fds, chk_dst_chain = _linux_open_dir_chain(dst_parent_text)
            _linux_close_fds(chk_dst_fds)
        except Exception as exc:
            raise NativeRenameUncertain(f'bound ancestor path unavailable after rename: {exc}') from exc
        try:
            _linux_verify_chain_equal(chk_src_chain, binding.src_chain, 'source')
            _linux_verify_chain_equal(chk_dst_chain, binding.dst_chain, 'destination')
        except NativeRenameRefused as exc:
            raise NativeRenameUncertain(f'bound ancestor path changed after rename: {exc}') from exc
        return {'method': 'renameat2_noreplace'}
    except (NativeRenameRefused, NativeRenameUncertain):
        raise
    except OSError as exc:
        if completed or kernel_attempted:
            raise NativeRenameUncertain(f'Linux fd-bound rename failed after attempt: {exc}') from exc
        raise _linux_refused(f'Linux fd-bound rename refused: {exc}') from exc
    finally:
        _linux_close_fds(source_fds)
        _linux_close_fds(fds)


def _linux_open_copy_source(src, expected):
    """以绑定父目录 fd 打开复制源并核对身份/哈希前置条件；返回 (持有 fds, 数据 fd)。"""
    parent_text, _, raw = _linux_split_parent(src)
    held = []
    try:
        chain_fds, chain = _linux_open_dir_chain(parent_text)
        held.extend(chain_fds)
        _linux_verify_source_ancestors(chain, _ancestor_identities(src))
        data = os.open(raw, os.O_RDONLY | _LINUX_O_NOFOLLOW | _LINUX_O_NONBLOCK | _LINUX_O_CLOEXEC,
                       dir_fd=chain_fds[-1])
        held.append(data)
        st = os.fstat(data)
        if (not stat.S_ISREG(st.st_mode) or stat.S_ISLNK(st.st_mode)
                or (int(st.st_dev), int(st.st_ino), int(st.st_size), int(st.st_mtime_ns), int(st.st_ctime_ns))
                != (expected.get('dev'), expected.get('ino'), expected.get('size'),
                    expected.get('mtime_ns'), expected.get('ctime_ns'))):
            raise _linux_refused('copy source identity changed before bound read; refused')
        return held, data
    except Exception:
        _linux_close_fds(held)
        raise


def _linux_execute_rmdir_bound(path, token):
    path = Path(path).absolute()
    try:
        parent_text, _, raw = _linux_split_parent(path)
    except ValueError as exc:
        raise _linux_refused(f'invalid Linux directory path; refused: {exc}') from exc
    fds, target_fds = [], []
    kernel_attempted = False
    completed = False
    try:
        fds, chain = _linux_open_dir_chain(parent_text)
        _linux_verify_source_ancestors(chain, _ancestor_identities(path))
        parent_fd = fds[-1]
        target_fd = os.open(raw, _LINUX_O_PATH | _LINUX_O_DIRECTORY | _LINUX_O_NOFOLLOW | _LINUX_O_CLOEXEC,
                            dir_fd=parent_fd)
        target_fds.append(target_fd)
        st = os.fstat(target_fd)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode) or not _fstat_matches_token(st, token):
            raise _linux_refused('empty directory identity changed before rmdir; refused')
        try:
            near = os.stat(raw, dir_fd=parent_fd, follow_symlinks=False)
        except OSError as exc:
            raise _linux_refused(f'directory entry missing/changed before rmdir: {exc}') from exc
        if (stat.S_ISLNK(near.st_mode) or not stat.S_ISDIR(near.st_mode)
                or (int(near.st_dev), int(near.st_ino)) != (int(token.get('dev')), int(token.get('ino')))):
            raise _linux_refused('directory basename changed at rmdir boundary; refused')
        kernel_attempted = True
        try:
            os.rmdir(raw, dir_fd=parent_fd)
        except OSError as exc:
            err = exc.errno or errno.EIO
            try:
                st_after = os.stat(raw, dir_fd=parent_fd, follow_symlinks=False)
            except FileNotFoundError:
                st_after = None
            except OSError:
                st_after = False
            if (st_after not in (None, False) and stat.S_ISDIR(st_after.st_mode)
                    and (int(st_after.st_dev), int(st_after.st_ino)) == (int(token.get('dev')), int(token.get('ino')))
                    and err in _LINUX_DEFINITE_REFUSAL_ERRNOS):
                raise _linux_refused(f'rmdir refused; errno {_linux_errno_name(err)}') from exc
            raise NativeRenameUncertain(
                f'Linux rmdir outcome uncertain (errno {_linux_errno_name(err)}); manual review required') from exc
        completed = True
        try:
            st_gone = os.stat(raw, dir_fd=parent_fd, follow_symlinks=False)
        except FileNotFoundError:
            st_gone = None
        except OSError as exc:
            raise NativeRenameUncertain(f'directory removal check failed after rmdir: {exc}') from exc
        if st_gone is not None:
            raise NativeRenameUncertain('directory still exists after fd-bound rmdir')
        try:
            original_after = os.fstat(target_fd)
        except FileNotFoundError:
            original_after = None
        except OSError as exc:
            raise NativeRenameUncertain(f'original directory check failed after rmdir: {exc}') from exc
        if original_after is not None and original_after.st_nlink > 1:
            raise NativeRenameUncertain(
                'original directory still linked after rmdir; basename replacement suspected; manual review required')
        return {'method': 'linux_rmdir_fd'}
    except (NativeRenameRefused, NativeRenameUncertain):
        raise
    except OSError as exc:
        if completed or kernel_attempted:
            raise NativeRenameUncertain(f'Linux fd-bound rmdir failed after attempt: {exc}') from exc
        raise _linux_refused(f'Linux fd-bound rmdir refused: {exc}') from exc
    finally:
        _linux_close_fds(target_fds)
        _linux_close_fds(fds)


def rename_noreplace(src, dst):
    """内核级不覆盖改名，文件和目录均支持；Windows/Linux 只走句柄/fd 绑定原语，不退回路径式改名。"""
    src, dst = Path(src).absolute(), Path(dst).absolute()
    if os.name == 'nt':
        try:
            no_links(src); no_links(dst)
        except OSError as exc:
            raise NativeRenameRefused(f'link/reparse path refused: {exc}',
                                      winerror=getattr(exc, 'winerror', None)) from exc
        binding = _RENAME_EXPECTATION.get()
        if binding is not None:
            if (not isinstance(binding, _RenameBinding)
                    or binding.src_key != _path_key(src) or binding.dst_key != _path_key(dst)):
                raise _win_refused(0, 'rename expectation binding mismatch; refused')
            return _execute_handle_rename(src, dst, binding)
        snapshot = identity(src, _digest)
        binding = _capture_rename_binding(src, dst, snapshot)
        return _execute_handle_rename(src, dst, binding)
    if sys.platform.startswith('linux'):
        try:
            no_links(src); no_links(dst)
        except OSError as exc:
            raise _linux_refused(f'link/symlink path refused: {exc}') from exc
        binding = _RENAME_EXPECTATION.get()
        if binding is not None:
            if (not isinstance(binding, _LinuxBinding)
                    or binding.src_key != _path_key(src) or binding.dst_key != _path_key(dst)):
                raise _linux_refused('Linux rename expectation binding mismatch; refused')
            return _linux_execute_rename(src, dst, binding)
        snapshot = identity(src, _digest)
        binding = _linux_capture_binding(src, dst, snapshot)
        return _linux_execute_rename(src, dst, binding)
    no_links(src); no_links(dst)
    raise OSError(errno.ENOTSUP, 'atomic no-replace unsupported; refused')


def in_frozen_extraction(path):
    """打包冻结后的资源目录不是持久化操作日志位置。"""
    root = getattr(sys, '_MEIPASS', None)
    if not getattr(sys, 'frozen', False) or not root: return False
    try:
        Path(path).resolve().relative_to(Path(root).resolve())
        return True
    except ValueError:
        return False


def persistent_journal_dir():
    """绝不使用 __file__/_MEIPASS、临时解包目录或任意当前工作目录。"""
    if os.name == 'nt':
        default = Path.home() / 'AppData' / 'Local'
        base = Path(os.environ.get('LOCALAPPDATA') or default)
    else:
        default = Path.home() / '.local' / 'state'
        base = Path(os.environ.get('XDG_STATE_HOME') or default)
    if not base.is_absolute(): base = default
    return base / 'anime_renamer' / 'journals'


def journal_name(prefix='file_ops'):
    return prefix + '_' + time.strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex + '.jsonl'


def sync_parent(path):
    # Windows/POSIX 文件系统行为不同：fsync(文件) 是必须的；目录刷盘
    # 属于尽力而为。这不保证存储/控制器故障下绝对安全。
    if os.name != 'nt':
        try:
            fd = os.open(str(Path(path).parent), os.O_RDONLY | getattr(os, 'O_DIRECTORY', 0))
            try: os.fsync(fd)
            finally: os.close(fd)
        except OSError:
            pass


def identity(path, hasher, include_hash=True):
    p = Path(path); no_links(p); s = p.lstat()
    token = {'dev': s.st_dev, 'ino': s.st_ino, 'size': s.st_size,
             'mtime_ns': s.st_mtime_ns, 'ctime_ns': s.st_ctime_ns,
             'type': 'dir' if stat.S_ISDIR(s.st_mode) else 'file'}
    if not token['ino']:
        raise OSError('filesystem provides no stable file identity; manual review')
    if stat.S_ISREG(s.st_mode):
        if include_hash: token['hash'] = hasher(p)
    elif stat.S_ISDIR(s.st_mode):
        # 忽略因合法子项改名而变化的目录时间戳；仍保留
        # 递归成员与文件内容证据，供逆序回滚使用。
        members = []
        for child in sorted(p.rglob('*')):
            no_links(child); st = child.lstat()
            if not (stat.S_ISREG(st.st_mode) or stat.S_ISDIR(st.st_mode)):
                raise OSError('unsupported directory member')
            members.append([child.relative_to(p).as_posix(), st.st_dev, st.st_ino,
                            'dir' if child.is_dir() else 'file',
                            None if child.is_dir() else st.st_size,
                            None if child.is_dir() else st.st_mtime_ns,
                            None if child.is_dir() or not include_hash else hasher(child)])
        token['tree'] = hashlib.sha256(json.dumps(members, ensure_ascii=False).encode()).hexdigest()
    else:
        raise OSError('not a regular file/directory')
    return token


def identity_matches(actual, expected, moved=False):
    if not expected: return False
    keys = ['dev', 'ino', 'type', 'tree'] if expected.get('type') == 'dir' else ['dev', 'ino', 'size', 'mtime_ns', 'hash']
    if not moved and expected.get('type') != 'dir': keys.append('ctime_ns')
    return all(actual.get(k) == expected.get(k) for k in keys)


def owned(path, expected, hasher):
    if not expected or not lexists(path): return False
    try:
        return identity_matches(identity(path, hasher), expected)
    except OSError:
        return False


def _moved_identity_matches(actual, expected):
    """跨目录改名后的对象身份核对；Linux 网络挂载改名可能只刷新 mtime，内容仍须精确匹配哈希。"""
    if (sys.platform.startswith('linux') and isinstance(actual, dict) and isinstance(expected, dict)
            and expected.get('type') == 'file'):
        return all(actual.get(k) == expected.get(k) for k in ('dev', 'ino', 'type', 'size', 'hash'))
    return identity_matches(actual, expected, moved=True)


def preserve_times(source, output):
    """通过已打开的句柄/文件描述符复制时间，不依赖可被替换的路径名。"""
    if os.name == 'nt':
        import msvcrt
        from ctypes import wintypes
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        get, put = api.GetFileTime, api.SetFileTime
        ptr = ctypes.POINTER(wintypes.FILETIME)
        get.argtypes = put.argtypes = [wintypes.HANDLE, ptr, ptr, ptr]
        get.restype = put.restype = wintypes.BOOL
        c, a, w = wintypes.FILETIME(), wintypes.FILETIME(), wintypes.FILETIME()
        if not get(msvcrt.get_osfhandle(source.fileno()),ctypes.byref(c),ctypes.byref(a),ctypes.byref(w)):
            raise ctypes.WinError(ctypes.get_last_error())
        if not put(msvcrt.get_osfhandle(output.fileno()),None,ctypes.byref(a),ctypes.byref(w)):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        s = os.fstat(source.fileno()); os.utime(output.fileno(), ns=(s.st_atime_ns,s.st_mtime_ns))


class DurableJournal:
    def __init__(self, path):
        self.path = Path(path).absolute(); no_links(self.path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open('xb') as f:
            f.write((json.dumps({'journal_version': 1, 'event': 'header', 'run_id': uuid.uuid4().hex})+'\n').encode())
            f.flush(); os.fsync(f.fileno()); self.token = os.fstat(f.fileno())
        sync_parent(self.path)

    def append(self, rec):
        no_links(self.path)
        fd = os.open(str(self.path), os.O_WRONLY | os.O_APPEND | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0))
        with os.fdopen(fd, 'ab') as f:
            s = os.fstat(f.fileno())
            if (s.st_dev, s.st_ino) != (self.token.st_dev, self.token.st_ino):
                raise JournalError('journal identity changed')
            f.write((json.dumps(rec, ensure_ascii=False)+'\n').encode('utf-8'))
            f.flush(); os.fsync(f.fileno())
        s = self.path.lstat()
        if (s.st_dev, s.st_ino) != (self.token.st_dev, self.token.st_ino):
            raise JournalError('journal path replaced')


class SafeRecorder:
    def __init__(self, dry_run=True, journal_path=None, hasher=None, redact=str):
        self.dry_run, self.ops = dry_run, JournalRecords()
        self.hasher, self.redact = hasher, redact
        self.preferred = Path(journal_path) if journal_path else None
        self.journal = None; self.halted = False

    @property
    def journal_path(self):
        return self.journal.path if self.journal else None

    def ensure_journal(self, preferred=None):
        if self.dry_run: return None
        if self.halted: raise JournalError('recorder halted after journal failure')
        if self.journal:
            if lexists(recovery_lock_path(self.journal.path)):
                self.halted=True
                raise JournalError('parent recovery gate remains; no forward mutations')
            return self.journal.path
        first = self.preferred or (Path(preferred) if preferred else None)
        if first is None: raise JournalError('no persistent journal location')
        try:
            if in_frozen_extraction(first):
                raise OSError('frozen extraction directory is not persistent')
            self.journal = DurableJournal(first)
        except OSError as first_error:
            if lexists(first):
                self.halted = True
                raise JournalError('journal path already exists or creation failed after opening; never overwrite/reuse') from first_error
            try:
                fallback = persistent_journal_dir() / journal_name()
                if in_frozen_extraction(fallback):
                    raise OSError('fallback points into frozen extraction directory')
                self.journal = DurableJournal(fallback)
            except OSError as e:
                self.halted = True; raise JournalError('no durable journal location: '+self.redact(e)) from e
        self.ops.journal_path = self.journal.path
        self.ops.journal_identity = {'dev': self.journal.token.st_dev, 'ino': self.journal.token.st_ino}
        print(self.redact('Durable operation journal: '+str(self.journal.path)), flush=True)
        return self.journal.path

    def _append(self, rec):
        if self.halted: raise JournalError('recorder halted')
        if self.journal:
            try: self.journal.append(rec)
            except OSError as e:
                self.halted = True; raise JournalError('journal flush failed: '+self.redact(e)) from e

    def checkpoint(self, phase, rec):
        """内部空操作边界，供确定性的子进程崩溃测试打补丁。"""

    def record(self, op, kind, src, dst=None, ok=True, error=None, extra=None):
        rec = {**dict(extra or {}), 'ts': time.strftime('%Y-%m-%d %H:%M:%S'),
               'op': op, 'kind': kind, 'src': str(src) if src is not None else None,
               'dst': str(dst) if dst is not None else None, 'dry_run': self.dry_run, 'ok': ok}
        if self.journal: rec['origin_journal'] = str(self.journal.path)
        if error: rec['error'] = self.redact(str(error))
        rec.pop('event', None)
        self._append({**rec, 'event': 'result'})
        self.ops.append(rec)
        return rec

    def amend(self, rec, **fields):
        updated = {**rec, **fields}
        self._append({**updated, 'event': 'result'})
        for item in self.ops:
            if item.get('op_id') and item.get('op_id') == rec.get('op_id'): item.update(fields)
        rec.update(fields)

    def _intent(self, op, kind, src, dst, extra):
        self.ensure_journal(Path(src).parent / journal_name())
        rec = {**extra, 'op_id': uuid.uuid4().hex, 'op': op, 'kind': kind,
               'src': str(src), 'dst': str(dst) if dst else None, 'dry_run': False,
               'ok': False, 'event': 'intent', 'origin_journal': str(self.journal.path)}
        self._append(rec); self.checkpoint('intent', rec)
        return rec

    def _planned_vacated(self, path):
        return any(r.get('op')=='rename' and r.get('ok') and r.get('src') and Path(r['src']).resolve()==Path(path).resolve() for r in self.ops)

    def rename(self, src, dst, kind, extra=None, expected_source_identity=None, expected_source_stamp=None, expected_source_hash=None, expected_source_ancestors=None, expected_source_native=None):
        src, dst = Path(src).absolute(), Path(dst).absolute(); extra = dict(extra or {})
        if self.halted: raise JournalError('recorder halted')
        if src == dst:
            return bool(self.record('rename', kind, src, dst, extra={**extra,'skipped':'same path'}))
        if not lexists(src) or lexists(dst):
            self.record('rename', kind, src, dst, ok=False, error='source missing or destination exists', extra=extra); return False
        if self.dry_run:
            self.record('rename', kind, src, dst, extra=extra); return True
        try:
            if expected_source_identity and not owned(src, expected_source_identity, self.hasher):
                raise OSError('source ownership changed before reverse operation')
            snapshot = identity(src, self.hasher)
            source_ancestors = _ancestor_identities(src)
            if expected_source_ancestors is not None and source_ancestors != expected_source_ancestors:
                raise OSError('source ancestor ownership changed before reverse operation')
            if expected_source_hash and snapshot.get('hash')!=expected_source_hash:
                raise OSError('planned source content hash changed; refuse adopting new content')
            if expected_source_stamp is not None and tuple(snapshot[k] for k in ('size','mtime_ns','dev','ino')) != tuple(expected_source_stamp):
                raise OSError('planned source identity/stamp changed; refuse adopting replacement')
            if expected_source_identity and not identity_matches(snapshot, expected_source_identity):
                raise OSError('source identity changed during reverse preflight')
            native_source = None; dst_anchor = None
            if os.name == 'nt':
                if expected_source_native is not None and not _valid_native_record(expected_source_native):
                    raise OSError('source native identity evidence invalid')
                native_source = _capture_source_native(src, snapshot)
                if expected_source_native is not None and not _same_native_record(native_source.record(), expected_source_native):
                    raise OSError('source native identity changed before reverse operation')
                dst_anchor = _capture_destination_anchor(src, dst, source_ancestors)
            elif sys.platform.startswith('linux'):
                dst_anchor = _linux_capture_destination_anchor(src, dst, source_ancestors)
            intent_extra = {**extra,'source_identity':snapshot,'source_ancestors':source_ancestors}
            if native_source is not None:
                intent_extra['source_native_identity'] = native_source.record()
            intent = self._intent('rename',kind,src,dst,intent_extra)
            extra = {**intent}; extra.pop('event',None)
            no_links(dst)
            dst.parent.mkdir(parents=True,exist_ok=True)
            if not owned(src,snapshot,self.hasher): raise OSError('source changed before rename')
            if expected_source_ancestors is not None and not _ancestors_owned(src, expected_source_ancestors): raise OSError('source ancestors changed before rename')
            binding = None
            if os.name == 'nt':
                binding = _capture_rename_binding(
                    src, dst, snapshot, expected_ancestors=source_ancestors,
                    source_native=native_source, dst_anchor=dst_anchor,
                )
            elif sys.platform.startswith('linux'):
                binding = _linux_capture_binding(
                    src, dst, snapshot, expected_ancestors=source_ancestors, dst_anchor=dst_anchor,
                )
            self.checkpoint('before_rename',intent)
            if not owned(src,snapshot,self.hasher): raise OSError('source changed at rename boundary')
            if expected_source_ancestors is not None and not _ancestors_owned(src, expected_source_ancestors): raise OSError('source ancestors changed at rename boundary')
            extra['mutation_attempted'] = True
            ctx_token = _RENAME_EXPECTATION.set(binding) if binding is not None else None
            try:
                move_result = rename_noreplace(src,dst)
            finally:
                if ctx_token is not None: _RENAME_EXPECTATION.reset(ctx_token)
            extra['mutation_completed'] = True
            self.checkpoint('renamed_before_result',intent)
            sync_parent(src); sync_parent(dst)
            extra['dest_identity'] = identity(dst,self.hasher)
            extra['dest_ancestors'] = _ancestor_identities(dst)
            # 同卷改名后，源的 dev/ino 身份必须保持不变。
            if not _moved_identity_matches(extra['dest_identity'], snapshot):
                raise OSError('renamed object identity mismatch; manual review')
            if os.name == 'nt':
                dest_native = _native_result_record(move_result, dst)
                if not _same_native_record(dest_native, extra.get('source_native_identity')):
                    raise OSError('renamed native identity mismatch; manual review')
                if isinstance(move_result, dict) and move_result.get('method'):
                    extra['native_rename_method'] = move_result.get('method')
                extra['dest_native_identity'] = dest_native
            elif sys.platform.startswith('linux'):
                if isinstance(move_result, dict) and move_result.get('method'):
                    extra['native_rename_method'] = move_result.get('method')
            receipt = self.record('rename',kind,src,dst,extra=extra)
            if extra.get('recovery_action'): self.checkpoint('receipt_durable', receipt)
            return True
        except JournalError: raise
        except OSError as e:
            if extra.get('mutation_completed') or (extra.get('mutation_attempted') and (not definite_native_refusal(e) or not owned(src,snapshot,self.hasher))):
                extra['recovery_review'] = True
            self.record('rename',kind,src,dst,ok=False,error=e,extra=extra)
            if extra.get('recovery_review'):
                self.halted = True
                raise JournalError('rename outcome uncertain; durable evidence retained; manual review required') from e
            return False

    def copy(self, src, dst, kind, extra=None):
        src, dst = Path(src).absolute(), Path(dst).absolute(); extra = dict(extra or {})
        if self.halted: raise JournalError('recorder halted')
        logical_src = extra.get('source_original',str(src))
        if not src.is_file() or (lexists(dst) and not (self.dry_run and self._planned_vacated(dst))):
            self.record('copy',kind,logical_src,dst,ok=False,error='source missing or destination exists',extra=extra); return False
        if self.dry_run:
            for k in ['src_hash','dest_hash','old_hash']: extra.pop(k,None)
            self.record('copy',kind,logical_src,dst,extra={**extra,'hash_skipped':'dry_run'}); return True
        source_held = []
        try:
            before = identity(src,self.hasher); digest = before['hash']
            source_fd = None
            if sys.platform.startswith('linux'):
                source_held, source_fd = _linux_open_copy_source(src, before)
            temp = dst.parent / ('.anime_renamer_partial_'+uuid.uuid4().hex)
            intent = self._intent('copy',kind,logical_src,dst,{**extra,'read_src':str(src),'src_hash':digest,'source_identity':before,'private_temp':str(temp)})
            extra={**intent}; extra.pop('event',None)
            no_links(dst); dst.parent.mkdir(parents=True,exist_ok=True); no_links(dst)
            if sys.platform.startswith('linux'):
                with os.fdopen(os.dup(source_fd),'rb') as source_stream, temp.open('xb') as out:
                    self._append({**intent,'event':'phase','phase':'temp_created'}); self.checkpoint('temp_created',intent)
                    shutil.copyfileobj(source_stream,out,1024*1024); out.flush(); preserve_times(source_stream, out); os.fsync(out.fileno())
            else:
                with src.open('rb') as source, temp.open('xb') as out:
                    self._append({**intent,'event':'phase','phase':'temp_created'}); self.checkpoint('temp_created',intent)
                    shutil.copyfileobj(source,out,1024*1024); out.flush(); preserve_times(source, out); os.fsync(out.fileno())
            self.checkpoint('temp_written',intent)
            if sys.platform.startswith('linux'):
                st_now = os.fstat(source_fd)
                if (not stat.S_ISREG(st_now.st_mode)
                        or (int(st_now.st_dev), int(st_now.st_ino), int(st_now.st_size), int(st_now.st_mtime_ns), int(st_now.st_ctime_ns))
                        != (before.get('dev'), before.get('ino'), before.get('size'), before.get('mtime_ns'), before.get('ctime_ns'))):
                    raise OSError('source changed during bound copy; private temp retained')
            if self.hasher(temp)!=digest or not owned(src,before,self.hasher):
                raise OSError('source changed or partial-copy checksum failed; private temp retained')
            extra['temp_identity']=identity(temp,self.hasher); extra['dest_hash']=digest
            if extra['temp_identity'].get('hash') != digest:
                raise OSError('private temp checksum changed before publish; manual review')
            binding = None
            if os.name == 'nt':
                temp_ancestors = _ancestor_identities(temp)
                binding = _capture_rename_binding(temp, dst, extra['temp_identity'], expected_ancestors=temp_ancestors)
                extra['temp_native_identity'] = binding.source.record()
            elif sys.platform.startswith('linux'):
                temp_ancestors = _ancestor_identities(temp)
                binding = _linux_capture_binding(temp, dst, extra['temp_identity'], expected_ancestors=temp_ancestors)
            self._append({**extra,'event':'phase','phase':'publish_intent'})
            self.checkpoint('before_publish',extra)
            if not owned(temp,extra['temp_identity'],self.hasher) or not owned(src,before,self.hasher):
                raise OSError('source/private-temp ownership changed before publish')
            extra['mutation_attempted'] = True
            ctx_token = _RENAME_EXPECTATION.set(binding) if binding is not None else None
            try:
                move_result = rename_noreplace(temp,dst)
            finally:
                if ctx_token is not None: _RENAME_EXPECTATION.reset(ctx_token)
            extra['mutation_completed'] = True
            self.checkpoint('published_before_result',extra)
            sync_parent(dst)
            extra['dest_identity']=identity(dst,self.hasher)
            if not _moved_identity_matches(extra['dest_identity'], extra['temp_identity']):
                raise OSError('published copy ownership/content changed; manual review')
            if os.name == 'nt':
                dest_native = _native_result_record(move_result, dst)
                if not _same_native_record(dest_native, extra.get('temp_native_identity')):
                    raise OSError('published copy native identity mismatch; manual review')
                if isinstance(move_result, dict) and move_result.get('method'):
                    extra['native_rename_method'] = move_result.get('method')
                extra['dest_native_identity'] = dest_native
            elif sys.platform.startswith('linux'):
                if isinstance(move_result, dict) and move_result.get('method'):
                    extra['native_rename_method'] = move_result.get('method')
            self.record('copy',kind,logical_src,dst,extra=extra); return True
        except JournalError: raise
        except (OSError,ValueError) as e:
            if extra.get('mutation_completed') or (extra.get('mutation_attempted') and (not definite_native_refusal(e) or not owned(temp,extra.get('temp_identity'),self.hasher))):
                extra['recovery_review'] = True
            self.record('copy',kind,logical_src,dst,ok=False,error=e,extra=extra)
            if extra.get('recovery_review'):
                self.halted = True
                raise JournalError('copy publication outcome uncertain; durable evidence retained; manual review required') from e
            return False
        finally:
            if source_held:
                _linux_close_fds(source_held)

    def rmdir_empty(self,path,kind='empty_dir'):
        path=Path(path).absolute()
        if self.dry_run: self.record('rmdir',kind,path); return True
        extra={}
        try:
            no_links(path)
            if any(path.iterdir()): raise OSError('directory not empty')
            snapshot=identity(path,self.hasher)
            intent=self._intent('rmdir',kind,path,None,{'source_identity':snapshot})
            extra={k:v for k,v in intent.items() if k!='event'}
            if not owned(path,snapshot,self.hasher): raise OSError('empty directory ownership changed')
            extra['mutation_attempted']=True
            if sys.platform.startswith('linux'):
                _linux_execute_rmdir_bound(path, snapshot)
            else:
                path.rmdir()
            extra['mutation_completed']=True
            self.checkpoint('rmdir_before_result',intent); sync_parent(path)
            self.record('rmdir',kind,path,extra=extra); return True
        except JournalError: raise
        except OSError as e:
            if extra.get('mutation_completed') or (extra.get('mutation_attempted') and not definite_native_refusal(e)):
                extra['recovery_review']=True
            self.record('rmdir',kind,path,ok=False,error=e,extra=extra)
            if extra.get('recovery_review'):
                self.halted=True
                raise JournalError('directory removal outcome uncertain; manual review required') from e
            return False

    def save_jsonl(self,path):
        path=Path(path).absolute()
        if self.journal and path==self.journal.path: return path
        path.parent.mkdir(parents=True,exist_ok=True); no_links(path)
        # 快照仍是旧的结果型 JSONL；绝不截断更早的日志。
        with path.open('x',encoding='utf-8') as f:
            for rec in self.ops: f.write(json.dumps(rec,ensure_ascii=False)+'\n')
            f.flush(); os.fsync(f.fileno())
        return path


def normalize_records(records):
    """兼容旧的结果型 JSONL 与新意图/阶段/结果记录；绝不推断崩溃操作为成功。"""
    result=JournalRecords(journal_path=getattr(records,'journal_path',None)); pending={}; by_id={}
    for field in ('journal_identity','journal_prefix'):
        if hasattr(records, field): setattr(result, field, getattr(records, field))
    for raw in records:
        rec=dict(raw); event=rec.get('event')
        if event=='header': continue
        oid=rec.get('op_id')
        if event in ('intent','phase'):
            if oid: pending[oid]=rec
            continue
        if event=='result' and oid:
            pending.pop(oid,None)
            if oid in by_id: result[by_id[oid]]=rec
            else: by_id[oid]=len(result); result.append(rec)
        else: result.append(rec)
    for rec in pending.values():
        result.append({**rec,'ok':False,'recovery_review':True,'error':'unfinished durable intent: manual recovery review; no automatic inference'})
    return result


def _parse_records(path):
    raw=JournalRecords(journal_path=path)
    no_links(path)
    with Path(path).open('rb') as f:
        before=os.fstat(f.fileno()); data=f.read(); after=os.fstat(f.fileno())
    current=Path(path).lstat()
    keys=('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns')
    if any(getattr(before,k)!=getattr(after,k) for k in keys) or (current.st_dev,current.st_ino)!=(after.st_dev,after.st_ino):
        raw.append(_review('journal changed while loading'))
    raw.journal_identity={'dev':after.st_dev,'ino':after.st_ino}
    raw.journal_prefix={'size':len(data),'hash':hashlib.sha256(data).hexdigest()}
    for number,line in enumerate(data.splitlines(),1):
        if not line.strip(): continue
        try:
            rec=json.loads(line.decode('utf-8'))
            if not isinstance(rec,dict): raise ValueError('not an object')
            raw.append(rec)
        except (ValueError,TypeError):
            raw.append(_review('corrupt/partial journal line '+str(number)))
    return normalize_records(raw)


def _review(message):
    return {'recovery_review':True,'ok':False,'dry_run':False,'error':message}


def _digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''): h.update(block)
    return h.hexdigest()


def recovery_lock_path(parent):
    p=Path(parent).absolute()
    return p.with_name(p.name+'.recovery.lock')


def load_records(path, _seen=(), _ignore_lock=False):
    p=Path(path).absolute(); key=str(p)
    if key in _seen or len(_seen)>=12:
        return JournalRecords([_review('cyclic/excessive recovery journal references')], p)
    result=_parse_records(p)
    if not _ignore_lock and lexists(recovery_lock_path(p)):
        result.append(_review('recovery session lock remains; manual review; never auto-delete'))
    origins={str(Path(r['origin_journal']).absolute()) for r in result if r.get('origin_journal')}
    if len(origins)>1:
        result.append(_review('mixed journal origins'))
    elif origins and key not in origins:
        # 保留现有 save_jsonl 快照接口，但绝不让副本
        # 变成丢弃原始会话的独立恢复根。
        try:
            original=load_records(next(iter(origins)), (*_seen,key))
            if any(r.get('recovery_review') for r in original): raise OSError('original recovery state requires review')
            by_id={r.get('op_id'):r for r in original if r.get('op_id')}
            for rec in result:
                if rec.get('ok') and not rec.get('recovery_action') and not rec.get('skipped') and rec.get('op') in ('copy','rename','rmdir'):
                    matched=by_id.get(rec.get('op_id'))
                    if not matched or {k:v for k,v in rec.items() if k!='event'} != {k:v for k,v in matched.items() if k!='event'}:
                        raise OSError('snapshot operations differ from current original journal')
            result.journal_path=original.journal_path
            result.journal_identity=original.journal_identity
            result.journal_prefix=original.journal_prefix
        except (OSError,ValueError,TypeError) as e:
            result.append(_review('snapshot cannot detach original recovery evidence: '+str(e)))
    for rec in list(result):
        child=rec.get('child_journal') or rec.get('compensation_journal')
        if not child: continue
        try:
            child=Path(child)
            if not child.is_absolute(): raise OSError('relative child journal is not trusted')
            evidence=rec.get('child_identity')
            # 未完成的父级意图已仅供人工审核；旧式未封存的
            # 补偿关联即使当前可解析，也不能证明操作完成。
            if evidence and not owned(child,evidence,_digest): raise OSError('child ownership/content changed')
            children=load_records(child, (*_seen,key))
            if any(r.get('recovery_review') for r in children): raise OSError('child is unfinished/corrupt/uncertain')
            if not evidence: raise OSError('child lacks durable completion seal')
        except (OSError,ValueError,TypeError) as e:
            result.append(_review('related recovery journal requires review: '+str(e)))
    return result


class RecoverySession:
    """跨反向操作与修订记录的小型只追加父级恢复意图。

    每份父日志的独占恢复门禁只串行化协作的恢复调用；
    它不能锁住下载器或任意文件系统写入者。
    """
    def __init__(self,parent,journal_path,hasher,redact=str):
        self.parent=Path(parent).absolute(); self.hasher=hasher; self.redact=redact
        self.recorder=SafeRecorder(False,journal_path=journal_path or self.parent.parent/journal_name('rollback_ops'),hasher=hasher,redact=redact)
        self.lock=recovery_lock_path(self.parent); self.active=False; self.failed=False

    def __enter__(self):
        if any(r.get('recovery_review') for r in load_records(self.parent)):
            raise JournalError('parent/child recovery state requires manual review')
        try:
            lock=DurableJournal(self.lock)
            lock.append({'event':'recovery_lock','parent':str(self.parent)})
            self.lock_identity=identity(self.lock,_digest)
        except OSError as e: raise JournalError('recovery already active or lock unavailable; no mutation') from e
        # 取得每份父日志的独占门禁后再次复核。
        if any(r.get('recovery_review') for r in load_records(self.parent,_ignore_lock=True)):
            raise JournalError('recovery evidence changed; lock retained for review')
        self.recorder.ensure_journal()
        no_links(self.parent)
        self.parent_writer=DurableJournal.__new__(DurableJournal)
        self.parent_writer.path=self.parent
        self.parent_writer.token=self.parent.stat()
        self.intent={'event':'intent','op':'recovery_session','kind':'recovery_session',
                     'op_id':uuid.uuid4().hex,'ok':False,'dry_run':False,'recovery_action':True,
                     'origin_journal':str(self.parent),'child_journal':str(self.recorder.journal_path)}
        try: self.parent_writer.append(self.intent)
        except OSError as e: raise JournalError('parent recovery intent flush failed; no reverse mutations') from e
        self.active=True
        return self

    def finish(self):
        if not self.active: raise JournalError('recovery session is not active')
        if self.failed: raise JournalError('partial/failed recovery; parent intent and lock retained for review')
        if any(r.get('recovery_review') or (not r.get('ok') and r.get('op')) for r in load_records(self.recorder.journal_path)):
            raise JournalError('child recovery is incomplete/uncertain')
        self.recorder.record('session','recovery_complete',self.parent,
                             extra={'recovery_action':True,'session_id':self.intent['op_id']})
        completed={**self.intent,'event':'result','ok':True,
                   'child_identity':identity(self.recorder.journal_path,_digest)}
        try: self.parent_writer.append(completed)
        except OSError as e: raise JournalError('parent completion flush failed; lock retained') from e
        if not owned(self.lock,self.lock_identity,_digest): raise JournalError('recovery lock ownership changed')
        try:
            self.lock.unlink(); sync_parent(self.lock)
        except OSError as e: raise JournalError('recovery completed but gate cleanup failed; manual review required') from e
        self.active=False

    def __exit__(self,kind,error,traceback):
        if kind is None: self.finish()
        # 发生任何异常时，有意同时保留持久父意图和门禁。
        return False


def _ancestor_identities(path):
    """祖先目录的结构性印记，不证明目录内容或没有任何写入者。"""
    result = []
    for parent in Path(path).absolute().parents:
        no_links(parent)
        token = parent.lstat()
        if not stat.S_ISDIR(token.st_mode) or not token.st_ino:
            raise OSError('unverifiable recovery ancestor')
        result.append({'path': str(parent), 'dev': token.st_dev,
                       'ino': token.st_ino, 'type': 'dir'})
    return result


def _valid_ancestors(stamps, path):
    if not isinstance(stamps, list) or len(stamps) != len(Path(path).absolute().parents):
        return False
    return all(isinstance(item, dict) and item.get('path') == str(parent)
               and type(item.get('dev')) is int and type(item.get('ino')) is int
               and item['ino'] > 0 and item.get('type') == 'dir'
               for item, parent in zip(stamps, Path(path).absolute().parents))


def _ancestors_owned(path, stamps):
    if not _valid_ancestors(stamps, path): return False
    try: return _ancestor_identities(path) == stamps
    except OSError: return False


def _receipt_token(token, kind='file'):
    if not isinstance(token, dict) or token.get('type') != kind: return False
    if not all(type(token.get(k)) is int for k in ('dev','ino','size','mtime_ns','ctime_ns')): return False
    digest = token.get('hash' if kind == 'file' else 'tree')
    return token['ino'] > 0 and isinstance(digest, str) and len(digest) == 64 and all(c in '0123456789abcdef' for c in digest)


class _RenameReceipts:
    """窄范围、读回校验的同日志改名谱系；绝不刷新所有权判断。

    只有已链接且实际完成的反向结果，才能把更完整的新文件身份交给前一条改名边。
    目录回执只重定位路径定位器，不负责叶节点 ctime。
    旧记录缺少字段时不交接；这不会启用崩溃后的自动续跑。
    """
    _core = ('op_id','op','kind','src','dst','dry_run','origin_journal',
             'source_identity','dest_identity','source_ancestors','dest_ancestors')

    def __init__(self, parent, requested, hasher, session=None):
        self.parent, self.hasher = Path(parent).absolute(), hasher
        self.requested = requested
        raw, data, token = self._read(self.parent)
        evidence = getattr(requested, 'journal_identity', None)
        if evidence and any(evidence.get(k) != token.get(k) for k in ('dev','ino')):
            raise JournalError('original journal identity changed since load')
        prefix = getattr(requested, 'journal_prefix', None)
        if prefix and (len(data) < prefix['size'] or hashlib.sha256(data[:prefix['size']]).hexdigest() != prefix['hash']):
            raise JournalError('original journal history changed since load')
        self.prefix, self.token = data, token
        self.enabled = bool(raw and raw[0].get('event') == 'header' and raw[0].get('journal_version') == 1)
        self.refresh(session)

    def _read(self, path):
        no_links(path)
        before = identity(path, _digest)
        data = Path(path).read_bytes()
        after = identity(path, _digest)
        if before != after or hashlib.sha256(data).hexdigest() != after['hash']:
            raise JournalError('recovery journal changed while reading')
        try:
            raw = [json.loads(line.decode('utf-8')) for line in data.splitlines() if line.strip()]
            if any(not isinstance(r, dict) for r in raw): raise ValueError('not objects')
            for record in raw:
                for key in ('op_id','undo_op_id','origin_journal','child_journal','src','dst'):
                    if record.get(key) is not None and not isinstance(record[key], str): raise ValueError('invalid journal field type: '+key)
        except (ValueError, TypeError) as exc:
            raise JournalError('invalid recovery receipt journal') from exc
        return raw, data, after

    def _child(self, rec):
        if not isinstance(rec.get('child_journal'), str): raise JournalError('invalid receipt child path')
        path = Path(rec['child_journal'])
        if not path.is_absolute() or not rec.get('child_identity') or not owned(path, rec['child_identity'], _digest):
            raise JournalError('unsealed/replaced recovery receipt child')
        raw, data, token = self._read(path)
        if not identity_matches(token, rec['child_identity']):
            raise JournalError('child seal changed during receipt read')
        records = normalize_records(raw)
        if any(r.get('recovery_review') for r in records):
            raise JournalError('incomplete recovery receipt child')
        markers = [r for r in records if r.get('op') == 'session' and r.get('kind') == 'recovery_complete']
        if len(markers) != 1 or records[-1] is not markers[0] or not markers[0].get('recovery_action') or not self._ok(markers[0]) or markers[0].get('session_id') != rec['op_id'] or markers[0].get('src') != str(self.parent):
            raise JournalError('receipt child is not bound to completed original session')
        return raw, str(path)

    @staticmethod
    def _ok(rec):
        return rec.get('ok') is True and rec.get('dry_run') is False and not rec.get('skipped') and not rec.get('recovery_review')

    def refresh(self, session=None):
        self.forward, self.locators, self.op_states, self.states, self.done = {}, {}, {}, [], set()
        if not self.enabled: return
        raw, data, token = self._read(self.parent)
        if any(token[k] != self.token[k] for k in ('dev','ino')) or not data.startswith(self.prefix):
            raise JournalError('original journal replaced or history rewritten')
        records = normalize_records(raw)
        active_id = None
        if session is not None:
            if not session.active or session.parent != self.parent or not owned(session.lock, session.lock_identity, _digest):
                raise JournalError('active recovery gate lost')
            if (token['dev'], token['ino']) != (session.parent_writer.token.st_dev, session.parent_writer.token.st_ino):
                raise JournalError('active original journal changed')
            active_id = session.intent['op_id']
            pending = [r for r in records if r.get('op_id') == active_id]
            if len(pending) != 1 or any(pending[0].get(k) != v for k,v in session.intent.items()):
                raise JournalError('active parent recovery intent changed or disappeared')
        elif lexists(recovery_lock_path(self.parent)):
            raise JournalError('recovery gate remains; no receipt consumption')
        for rec in records:
            if rec.get('recovery_review') and not (active_id and rec.get('op_id') == active_id and rec.get('op') == 'recovery_session' and rec.get('child_journal') == str(session.recorder.journal_path)):
                raise JournalError('unfinished/uncertain original receipt authority')
        intents, original, latest = {}, {}, {}
        for rec in raw:
            oid = rec.get('op_id')
            if not oid: continue
            if rec.get('event') == 'intent':
                if oid in intents: raise JournalError('duplicate/ambiguous original operation id')
                intents[oid] = rec
            if rec.get('event') != 'result' or rec.get('recovery_action') or rec.get('op') != 'rename': continue
            if oid in original and any(rec.get(k) != original[oid].get(k) for k in self._core):
                raise JournalError('original rename identity fields amended')
            latest[oid] = rec
            if self._ok(rec) and oid not in original: original[oid] = rec
        for oid, rec in original.items():
            intent = intents.get(oid)
            if not intent or any(intent.get(k) != rec.get(k) for k in ('op','kind','src','dst','origin_journal','source_identity','source_ancestors')): continue
            source, dest = rec.get('source_identity'), rec.get('dest_identity')
            kind = source.get('type') if isinstance(source, dict) else None
            if kind not in ('file','dir') or not _receipt_token(source, kind) or not _receipt_token(dest, kind) or not _moved_identity_matches(dest, source): continue
            if rec.get('origin_journal') != str(self.parent): continue
            end = latest[oid]
            if not self._ok(end) and not (end.get('compensated') is True and end.get('compensation') == 'ok'): continue
            self.forward[oid] = rec
        if sum(r.get('event') == 'header' for r in raw) != 1:
            raise JournalError('ambiguous original journal headers')
        for rec in self.requested:
            if (self._ok(rec) and rec.get('op') == 'rename' and rec.get('op_id')
                    and _receipt_token(rec.get('source_identity'), rec.get('source_identity',{}).get('type'))
                    and rec['op_id'] not in self.forward):
                raise JournalError('requested rename lacks authoritative native intent/result')
            original_rec = self.forward.get(rec.get('op_id'))
            if original_rec and any(rec.get(k) != original_rec.get(k) for k in self._core):
                raise JournalError('requested rename differs from original authority')
        seen = set()
        for rec in raw:
            if rec.get('event') != 'result': continue
            oid = rec.get('op_id')
            if oid in self.forward and oid not in seen:
                self._forward(self.forward[oid]); seen.add(oid)
            elif rec.get('op') == 'recovery_session' and self._ok(rec):
                children, child = self._child(rec)
                self._reverse_events(children, child)
        if session is not None:
            child = session.recorder.journal_path
            children, _, child_token = self._read(child)
            if (child_token['dev'], child_token['ino']) != (session.recorder.journal.token.st_dev, session.recorder.journal.token.st_ino):
                raise JournalError('active receipt child replaced')
            normalized = normalize_records(children)
            if any(r.get('recovery_review') for r in normalized): raise JournalError('active receipt result incomplete')
            self._reverse_events(children, str(child))
        for oid, rec in latest.items():
            if oid in self.forward and rec.get('compensated') and oid not in self.done:
                raise JournalError('compensation amendment lacks verified reverse receipt')

    def _forward(self, rec):
        oid, src, dst = rec['op_id'], Path(rec['src']), Path(rec['dst'])
        self.locators[oid] = {'src': src, 'dst': dst}
        if rec['source_identity']['type'] == 'dir':
            self._relocate(src, dst, rec, oid)
            return
        source_ancestors, dest_ancestors = rec.get('source_ancestors'), rec.get('dest_ancestors')
        matches = [s for s in self.states if s['location'] == src and s['token'] == rec['source_identity']
                   and s['ancestors'] is not None and s['ancestors'] == source_ancestors
                   and _valid_ancestors(source_ancestors, src)]
        if len(matches) > 1: raise JournalError('ambiguous rename lineage')
        state = matches[0] if matches else dict(stack=[], location=src, token=rec['source_identity'], ancestors=None, receipt=None)
        if not matches: self.states.append(state)
        state['stack'].append(oid)
        state.update(location=dst, token=rec['dest_identity'], receipt=None,
                     ancestors=dest_ancestors if _valid_ancestors(dest_ancestors, dst) else None)
        self.op_states[oid] = state

    @staticmethod
    def _rebase(path, source, destination):
        return destination / path.relative_to(source) if path == source or source in path.parents else path

    def _relocate(self, source, destination, event, excluded):
        for state in self.states:
            if not (state['location'] == source or source in state['location'].parents): continue
            stamps = state['ancestors']
            if stamps is not None:
                bound = next((a for a in stamps if a['path'] == str(source)), None)
                token = event['source_identity']
                if not bound or any(bound[k] != token[k] for k in ('dev','ino','type')):
                    state['ancestors'] = None
                elif _valid_ancestors(event.get('dest_ancestors'), destination):
                    inside = [{**a, 'path': str(self._rebase(Path(a['path']), source, destination))} for a in stamps
                              if Path(a['path']) == source or source in Path(a['path']).parents]
                    state['ancestors'] = inside + event['dest_ancestors']
                else: state['ancestors'] = None
            state['location'] = self._rebase(state['location'], source, destination)
        for oid, paths in self.locators.items():
            if oid == excluded: continue
            for key in ('src','dst'): paths[key] = self._rebase(paths[key], source, destination)

    def _reverse_events(self, records, child):
        intents = {}
        for rec in records:
            if rec.get('event') != 'intent': continue
            oid = rec.get('op_id')
            if not oid or oid in intents: raise JournalError('ambiguous reverse native intent')
            intents[oid] = rec
        seen = set()
        for rec in normalize_records(records):
            if not self._ok(rec) or not rec.get('recovery_action') or rec.get('op') != 'rename': continue
            oid = rec.get('undo_op_id')
            forward = self.forward.get(oid)
            if forward is None: continue  # 复制操作/旧记录缺少字段的回执不授予改名能力
            if rec.get('op_id') in seen or oid in self.done: raise JournalError('duplicate/consumed reverse receipt')
            seen.add(rec.get('op_id'))
            if rec.get('origin_journal') != child or not rec.get('mutation_completed') or not rec.get('op_id'):
                raise JournalError('reverse receipt lacks actual durable rename proof')
            intent = intents.get(rec['op_id'])
            fields = ('op','kind','src','dst','origin_journal','recovery_action','undo_op_id',
                      'source_identity','source_ancestors','handoff_receipt')
            if intent is None or any(intent.get(k) != rec.get(k) for k in fields):
                raise JournalError('reverse receipt lacks its matching durable native intent')
            paths = self.locators[oid]
            if rec.get('src') != str(paths['dst']) or rec.get('dst') != str(paths['src']):
                raise JournalError('reverse receipt path is not bound to original edge')
            if forward['source_identity']['type'] == 'dir':
                if not _receipt_token(rec.get('source_identity'), 'dir') or not _receipt_token(rec.get('dest_identity'), 'dir') or not identity_matches(rec.get('source_identity',{}), forward['dest_identity']) or not identity_matches(rec.get('dest_identity',{}), rec.get('source_identity',{}), moved=True):
                    raise JournalError('directory reverse receipt identity mismatch')
                self._relocate(paths['dst'], paths['src'], rec, oid)
            else:
                state = self.op_states[oid]
                if not state['stack'] or state['stack'][-1] != oid or state['location'] != paths['dst'] or rec.get('source_identity') != state['token'] or (state['ancestors'] is not None and rec.get('source_ancestors') != state['ancestors']):
                    raise JournalError('reverse receipt breaks exact file lineage')
                if not _receipt_token(rec.get('dest_identity')) or not _moved_identity_matches(rec['dest_identity'], rec['source_identity']):
                    raise JournalError('reverse receipt changed file identity')
                state['stack'].pop()
                state.update(location=paths['src'], token=rec['dest_identity'],
                             ancestors=rec.get('dest_ancestors') if _valid_ancestors(rec.get('dest_ancestors'), paths['src']) else None,
                             receipt={'journal': child, 'op_id': rec['op_id'], 'undo_op_id': oid})
            self.done.add(oid)

    def resolve(self, rec):
        oid = rec.get('op_id')
        if oid not in self.forward: return None
        if oid in self.done: return {'done': True}
        state = self.op_states.get(oid)
        if state is None or not state['stack'] or state['stack'][-1] != oid or state['ancestors'] is None:
            return None
        paths = self.locators[oid]
        if state['location'] != paths['dst'] or not _valid_ancestors(state['ancestors'], state['location']): return None
        if state['receipt'] is None and state['token'] != rec.get('dest_identity'): return None
        return dict(done=False, src=paths['src'], dst=paths['dst'], expected=state['token'],
                    ancestors=state['ancestors'], receipt=state['receipt'])


def rollback_records(ops,dry_run,hasher,redact=str,journal_path=None,parent_journal=None,recovery_session=None):
    records=normalize_records(ops)
    origins={r.get("origin_journal") for r in records if r.get("origin_journal")}
    anchor=getattr(records,"journal_path",None) or (next(iter(origins)) if len(origins)==1 else None)
    if len(origins)>1 or (anchor and parent_journal and Path(anchor).absolute()!=Path(parent_journal).absolute()):
        return [(_review('mixed or redirected recovery origin'),'review','original recovery journal context must not be redirected')]
    parent=anchor or parent_journal
    if recovery_session is None and parent:
        checked=load_records(parent)
        records.extend(r for r in checked if r.get("recovery_review"))
    pending=[r for r in records if r.get('recovery_review')]
    if pending:
        return [(r,'review','unfinished/corrupt journal: no automatic rollback; inspect all intents/results') for r in pending]
    real=[r for r in records if r.get('ok') and not r.get('dry_run') and not r.get('skipped') and not r.get('recovery_action')]
    reverse=SafeRecorder(dry_run,journal_path=journal_path,hasher=hasher,redact=redact); results=[]
    owned_session=None
    chain=None
    if parent:
        try: chain=_RenameReceipts(parent, records, hasher, recovery_session)
        except (OSError, ValueError, TypeError) as exc:
            return [(_review(str(exc)), 'review', 'rename receipt authority unavailable: '+redact(str(exc)))]
    def start_reverse():
        nonlocal reverse, owned_session, recovery_session
        if recovery_session is None:
            if not parent: raise JournalError('unanchored operation records; original journal required for recovery')
            owned_session=RecoverySession(parent,journal_path,hasher,redact)
            recovery_session=owned_session.__enter__()
        elif parent and Path(parent).absolute()!=recovery_session.parent:
            raise JournalError('recovery session does not belong to operation journal')
        elif not recovery_session.active:
            raise JournalError('recovery session is not active')
        reverse=recovery_session.recorder
    for rec in reversed(real):
        op=rec.get('op'); src=Path(rec['src']) if rec.get('src') else None; dst=Path(rec['dst']) if rec.get('dst') else None
        try:
            proof=None
            if chain is not None:
                chain.refresh(recovery_session)
                proof=chain.resolve(rec)
                if proof and proof.get('done'):
                    results.append((rec,'skip','original operation already undone by verified durable receipt')); continue
                if proof:
                    src,dst=proof['src'],proof['dst']
            if op=='rmdir':
                if src is None or lexists(src): results.append((rec,'skip','original path already exists/missing')); continue
                if dry_run: results.append((rec,'preview','mkdir '+str(src))); continue
                start_reverse()
                intent=reverse._intent('mkdir','rollback_empty_dir',src,None,{'recovery_action':True})
                no_links(src)
                src.mkdir(parents=True,exist_ok=False)
                reverse.record('mkdir','rollback_empty_dir',src,extra={**intent,'recovery_action':True})
                results.append((rec,'ok','empty directory recreated')); continue
            if op not in ('copy','rename') or src is None or dst is None:
                results.append((rec,'skip','unsupported/missing path')); continue
            if not lexists(dst): results.append((rec,'skip','current path absent (already undone or manual change)')); continue
            if op=='rename' and lexists(src): results.append((rec,'skip','original path exists; never overwrite')); continue
            expected=proof['expected'] if proof else rec.get('dest_identity')
            if not expected:
                results.append((rec,'review','legacy log readable but lacks ownership evidence; manual review')); continue
            expected_native = None
            if rec.get('dest_native_identity') is not None:
                if not _valid_native_record(rec.get('dest_native_identity')):
                    results.append((rec,'review','native identity evidence invalid; manual review')); continue
                expected_native = rec.get('dest_native_identity')
            if proof and not _ancestors_owned(dst,proof['ancestors']):
                results.append((rec,'skip','receipt ancestor identity changed; no handoff')); continue
            if not owned(dst,expected,hasher):
                results.append((rec,'skip','文件身份/哈希已变化，拒绝搬动无关文件')); continue
            if op=='copy':
                base=Path(rec['archive_root'])/'rolled_back_new' if rec.get('archive_root') else dst.parent/'rolled_back_new'
                rel=Path(rec.get('dest_rel') or dst.name)
                if rel.is_absolute() or '..' in rel.parts: raise OSError('unsafe rollback relative path')
                target=base/rel
                if lexists(target): target=target.with_name(target.stem+'_'+uuid.uuid4().hex+target.suffix)
            else: target=src
            if dry_run: results.append((rec,'preview',str(dst)+' -> '+str(target))); continue
            start_reverse()
            if chain is not None:
                chain.refresh(recovery_session)
                rebound=chain.resolve(rec)
                if rebound != proof: raise JournalError('receipt authority changed after acquiring recovery gate')
            extra={'recovery_action':True,'undo_op_id':rec.get('op_id')}
            if proof and proof.get('receipt'): extra['handoff_receipt']=proof['receipt']
            ok=reverse.rename(dst,target,'rollback_'+op,extra=extra, expected_source_identity=expected,
                              expected_source_ancestors=proof['ancestors'] if proof else None,
                              expected_source_native=expected_native)
            if ok and chain is not None: chain.refresh(recovery_session)
            results.append((rec,'ok' if ok else 'error','no-replace reverse operation'+('' if ok else ': '+str(reverse.ops[-1].get('error')))))
        except JournalError:
            if recovery_session:
                recovery_session.failed=True; recovery_session.recorder.halted=True
            raise
        except OSError as e: results.append((rec,'error',redact(str(e))))
    if recovery_session:
        recovery_session.failed = recovery_session.failed or any(status in ('error','review') for _,status,_ in results)
    if owned_session:
        if not owned_session.failed: owned_session.finish()
    return results
