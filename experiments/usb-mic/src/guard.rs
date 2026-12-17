//! Only the USB/IP client's initial request worker may schedule capture.
//! The pinned server uses one request thread per connection. Its separate
//! completion thread passes only transfers accepted by iso_endpoint().
use std::mem::{offset_of, size_of};
use std::sync::OnceLock;
use std::thread::{self, ThreadId};
use usbip_audio::{IsoEndpoint, IsoTiming, Setup, Speed, UsbDevice, EPIPE};
use windows_sys::Win32::Foundation::{ERROR_INSUFFICIENT_BUFFER, NO_ERROR};
use windows_sys::Win32::NetworkManagement::IpHelper::{GetTcpTable2, MIB_TCPROW2, MIB_TCPTABLE2};

pub struct Guard<D> {
    pub device: D,
    pub listener: u16,
    pub worker: OnceLock<ThreadId>,
}

// Windows owns both ends of this local connection. The client end is the
// kernel USB/IP driver. Fail closed if there are additional clients during
// enumeration or the OS cannot confirm ownership of this connection.
pub fn owners(port: u16) -> Result<Vec<u32>, String> {
    let mut buffer = vec![0u32; 8192];
    for _ in 0..4 {
        let mut bytes = (buffer.len() * 4) as u32;
        // GetTcpTable2 fills a variable-size table aligned on a DWORD.
        // Check count against allocation before forming the row slice.
        let table = buffer.as_mut_ptr().cast::<MIB_TCPTABLE2>();
        let code = unsafe { GetTcpTable2(table, &mut bytes, 0) };
        if code == ERROR_INSUFFICIENT_BUFFER {
            buffer.resize((bytes as usize).div_ceil(4) + 256, 0);
            continue;
        }
        if code != NO_ERROR {
            return Err(format!("GetTcpTable2 failed: {code}"));
        }
        let count = buffer[0] as usize;
        let header = offset_of!(MIB_TCPTABLE2, table);
        if count > (buffer.len() * 4 - header) / size_of::<MIB_TCPROW2>() {
            return Err("Inconsistent TCP connection table".into());
        }
        let rows = unsafe {
            std::slice::from_raw_parts(
                buffer
                    .as_ptr()
                    .cast::<u8>()
                    .add(header)
                    .cast::<MIB_TCPROW2>(),
                count,
            )
        };
        let localhost = u32::from_ne_bytes([127, 0, 0, 1]);
        return Ok(rows
            .iter()
            .filter(|row| {
                row.dwState == 5
                    && row.dwRemoteAddr == localhost
                    && row.dwLocalAddr == localhost
                    && u16::from_be(row.dwRemotePort as u16) == port
            })
            .map(|row| row.dwOwningPid)
            .collect());
    }
    Err("TCP table kept changing".into())
}

impl<D: UsbDevice> UsbDevice for Guard<D> {
    fn speed(&self) -> Speed {
        self.device.speed()
    }
    fn device_descriptor(&self) -> Vec<u8> {
        self.device.device_descriptor()
    }
    fn configuration_descriptor(&self) -> Vec<u8> {
        // The source is already processed digital audio. A microphone terminal
        // can trigger another Windows speech-enhancement pass in shared mode.
        // Use the line connector terminal so a call can get the unmodified mix.
        let mut bytes = self.device.configuration_descriptor();
        let mut offset = 0;
        while offset + 6 <= bytes.len() {
            let size = usize::from(bytes[offset]);
            if size < 2 {
                break;
            }
            if bytes[offset..offset + 3] == [17, 0x24, 0x02]
                && bytes[offset + 4..offset + 6] == [1, 2]
            {
                bytes[offset + 4..offset + 6].copy_from_slice(&0x0603u16.to_le_bytes());
            }
            offset += size;
        }
        bytes
    }
    fn control(&self, s: Setup, data: &[u8]) -> Result<Vec<u8>, i32> {
        let worker = thread::current().id();
        if self.worker.get().is_none() {
            if !matches!(owners(self.listener).as_deref(), Ok([4])) {
                return Err(EPIPE);
            }
            let _ = self.worker.set(worker);
        }
        if self.worker.get() != Some(&worker) {
            return Err(EPIPE);
        }
        if (s.request_type, s.request, s.value >> 8) == (0x80, 6, 2) {
            let mut cfg = self.configuration_descriptor();
            cfg.truncate(s.length as usize);
            return Ok(cfg);
        }
        self.device.control(s, data)
    }
    fn iso_endpoint(&self, address: u8) -> Option<IsoEndpoint> {
        if self.worker.get() != Some(&thread::current().id()) {
            return None;
        }
        self.device.iso_endpoint(address)
    }
    fn iso_out(&self, _: u8, _: IsoTiming, _: &[&[u8]]) {}
    fn iso_in(&self, a: u8, t: IsoTiming, c: &[usize], out: &mut Vec<u8>) -> Vec<usize> {
        self.device.iso_in(a, t, c, out)
    }
}
