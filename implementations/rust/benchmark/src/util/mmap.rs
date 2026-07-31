use std::ffi::c_void;
use std::fs::File;
use std::io;
use std::os::fd::AsRawFd;
use std::path::Path;
use std::ptr::NonNull;
use std::slice;

#[cfg(not(target_os = "linux"))]
compile_error!("the LineRate mmap benchmark implementation requires Linux");

/// A read-only Linux file mapping.
///
/// The mapping can be viewed as an immutable byte slice only while the backing
/// file's contents and length remain unchanged. [`MmapFile::open`] is therefore
/// unsafe: the caller must control that external filesystem invariant for the
/// complete lifetime of this value.
#[derive(Debug)]
pub struct MmapFile {
    ptr: NonNull<u8>,
    len: usize,
    _file: File,
}

impl MmapFile {
    /// Maps a regular file read-only.
    ///
    /// # Safety
    ///
    /// No process may modify or truncate the opened file until the returned
    /// `MmapFile` has been dropped. Violating this contract can invalidate the
    /// immutable slice returned by [`MmapFile::as_bytes`] or cause a bus error.
    pub unsafe fn open(path: impl AsRef<Path>) -> io::Result<Self> {
        let file = File::open(path)?;
        let metadata = file.metadata()?;
        if !metadata.is_file() {
            return Err(io::Error::new(
                io::ErrorKind::InvalidInput,
                "mmap input must be a regular file",
            ));
        }
        let len = checked_mapping_len(metadata.len())?;

        if len == 0 {
            return Ok(Self {
                ptr: NonNull::dangling(),
                len,
                _file: file,
            });
        }

        // SAFETY: `file` is an open regular file, `len` is nonzero and no
        // larger than `isize::MAX`, offset zero is page-aligned, and the caller
        // of `open` guarantees that the file remains unchanged for the mapping
        // lifetime. The return value is checked against MAP_FAILED below.
        let raw_ptr = unsafe {
            mmap(
                std::ptr::null_mut(),
                len,
                PROT_READ,
                MAP_PRIVATE,
                file.as_raw_fd(),
                0,
            )
        };
        if raw_ptr as isize == -1 {
            return Err(io::Error::last_os_error());
        }

        let Some(ptr) = NonNull::new(raw_ptr.cast::<u8>()) else {
            // SAFETY: `mmap` reported success for this exact nonempty range.
            // A successful mapping at address zero cannot be represented by
            // `NonNull`, so release it before returning an explicit error.
            let _ = unsafe { munmap(raw_ptr, len) };
            return Err(io::Error::other("mmap returned a null pointer"));
        };

        Ok(Self {
            ptr,
            len,
            _file: file,
        })
    }

    pub fn as_bytes(&self) -> &[u8] {
        if self.len == 0 {
            return &[];
        }

        // SAFETY: successful nonempty mappings provide a non-null, readable
        // range of `len` initialized bytes. `checked_mapping_len` guarantees
        // the slice-size bound, the borrow is tied to `self`, and the unsafe
        // constructor contract keeps the backing file immutable and untruncated.
        unsafe { slice::from_raw_parts(self.ptr.as_ptr(), self.len) }
    }

    pub fn len(&self) -> usize {
        self.len
    }

    pub fn is_empty(&self) -> bool {
        self.len == 0
    }
}

impl Drop for MmapFile {
    fn drop(&mut self) {
        if self.len > 0 {
            // SAFETY: `ptr` and `len` are the exact still-live range returned
            // by `mmap`; `&mut self` ensures no safe borrow from `as_bytes`
            // remains active while the mapping is released.
            let _ = unsafe { munmap(self.ptr.as_ptr().cast::<c_void>(), self.len) };
        }
    }
}

fn checked_mapping_len(file_len: u64) -> io::Result<usize> {
    if file_len > isize::MAX as u64 {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "file is too large to represent as a Rust slice",
        ));
    }

    usize::try_from(file_len)
        .map_err(|_| io::Error::new(io::ErrorKind::InvalidData, "file is too large to map"))
}

unsafe extern "C" {
    fn mmap(
        addr: *mut c_void,
        length: usize,
        prot: i32,
        flags: i32,
        fd: i32,
        offset: isize,
    ) -> *mut c_void;
    fn munmap(addr: *mut c_void, length: usize) -> i32;
}

const PROT_READ: i32 = 0x1;
const MAP_PRIVATE: i32 = 0x02;

#[cfg(test)]
mod tests {
    use super::{checked_mapping_len, MmapFile};
    use std::fs;
    use std::io::ErrorKind;
    use std::path::PathBuf;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn maps_file_bytes() {
        let path = temp_path("bytes");
        fs::write(&path, b"192.168.1.1\n10.0.0.5\n").unwrap();

        // SAFETY: this test exclusively owns the temporary file and does not
        // modify or truncate it until after the mapping has been dropped.
        let mapped = unsafe { MmapFile::open(&path) }.unwrap();
        assert_eq!(mapped.as_bytes(), b"192.168.1.1\n10.0.0.5\n");
        assert_eq!(mapped.len(), b"192.168.1.1\n10.0.0.5\n".len());
        assert!(!mapped.is_empty());

        drop(mapped);
        fs::remove_file(path).unwrap();
    }

    #[test]
    fn maps_empty_file() {
        let path = temp_path("empty");
        fs::write(&path, b"").unwrap();

        // SAFETY: this test exclusively owns the temporary file and does not
        // modify or truncate it until after the mapping has been dropped.
        let mapped = unsafe { MmapFile::open(&path) }.unwrap();
        assert_eq!(mapped.as_bytes(), b"");
        assert_eq!(mapped.len(), 0);
        assert!(mapped.is_empty());

        drop(mapped);
        fs::remove_file(path).unwrap();
    }

    #[test]
    fn reports_missing_file() {
        let path = temp_path("missing");

        // SAFETY: there is no mapping on the expected error path.
        let error = unsafe { MmapFile::open(path) }.unwrap_err();
        assert_eq!(error.kind(), ErrorKind::NotFound);
    }

    #[test]
    fn rejects_non_regular_file() {
        let path = temp_path("directory");
        fs::create_dir(&path).unwrap();

        // SAFETY: non-regular files are rejected before a mapping is created.
        let error = unsafe { MmapFile::open(&path) }.unwrap_err();
        assert_eq!(error.kind(), ErrorKind::InvalidInput);

        fs::remove_dir(path).unwrap();
    }

    #[test]
    fn rejects_lengths_larger_than_a_rust_slice() {
        let too_large = isize::MAX as u64 + 1;
        let error = checked_mapping_len(too_large).unwrap_err();
        assert_eq!(error.kind(), ErrorKind::InvalidData);
    }

    fn temp_path(name: &str) -> PathBuf {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        std::env::temp_dir().join(format!(
            "linerate-rust-mmap-{name}-{}-{nanos}",
            std::process::id()
        ))
    }
}
