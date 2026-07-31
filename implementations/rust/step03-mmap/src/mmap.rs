use std::ffi::c_void;
use std::fs::File;
use std::io;
use std::os::fd::AsRawFd;
use std::path::Path;
use std::ptr::NonNull;
use std::slice;

#[cfg(not(target_os = "linux"))]
compile_error!("the LineRate mmap tutorial requires Linux");

/// Educational read-only Linux mapping. The backing file must remain unchanged.
pub struct MmapFile {
    ptr: NonNull<u8>,
    len: usize,
    _file: File,
}

impl MmapFile {
    /// # Safety
    /// No process may modify or truncate the file until this mapping is dropped.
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

        // SAFETY: the file is open and regular, length is nonzero and within
        // Rust's slice bound, offset zero is aligned, and the caller guarantees
        // the backing file remains unchanged. MAP_FAILED is checked below.
        let ptr = unsafe {
            mmap(
                std::ptr::null_mut(),
                len,
                PROT_READ,
                MAP_PRIVATE,
                file.as_raw_fd(),
                0,
            )
        };
        if ptr as isize == -1 {
            return Err(io::Error::last_os_error());
        }

        let Some(ptr) = NonNull::new(ptr.cast::<u8>()) else {
            // SAFETY: mmap reported success for this exact nonempty range.
            let _ = unsafe { munmap(ptr, len) };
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

        // SAFETY: ptr/len describe the live read-only mapping; len is within
        // isize::MAX, the borrow is tied to self, and open's caller guarantees
        // that the backing file remains unchanged.
        unsafe { slice::from_raw_parts(self.ptr.as_ptr(), self.len) }
    }

    pub fn len(&self) -> usize {
        self.len
    }

    #[allow(dead_code)]
    pub fn is_empty(&self) -> bool {
        self.len == 0
    }
}

impl Drop for MmapFile {
    fn drop(&mut self) {
        if self.len > 0 {
            // SAFETY: ptr/len are the exact still-live range returned by mmap,
            // and &mut self prevents an outstanding safe borrow during Drop.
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
    use super::MmapFile;
    use std::fs;
    use std::path::PathBuf;
    use std::time::{SystemTime, UNIX_EPOCH};

    #[test]
    fn maps_file_bytes() {
        let path = temp_path("bytes");
        fs::write(&path, b"192.168.1.1\n10.0.0.5\n").unwrap();

        // SAFETY: the test owns and does not mutate the temporary file.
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

        // SAFETY: the test owns and does not mutate the temporary file.
        let mapped = unsafe { MmapFile::open(&path) }.unwrap();
        assert_eq!(mapped.as_bytes(), b"");
        assert_eq!(mapped.len(), 0);
        assert!(mapped.is_empty());

        drop(mapped);
        fs::remove_file(path).unwrap();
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
