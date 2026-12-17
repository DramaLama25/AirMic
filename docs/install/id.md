# Jadikan ponsel sebagai mikrofon di Windows

Opsi mikrofon USB masih dalam uji coba terbatas dengan AirMic 1.4-dev untuk Windows dan AirMic 1.2 untuk Android. Versi 1.3 untuk Windows yang tersedia bagi umum belum memiliki opsi ini. Mikrofon USB adalah perangkat virtual di PC. Suara dari ponsel tetap dikirim lewat Wi-Fi.

Gunakan Windows 11 x64 dan Android 8 atau yang lebih baru. Di PC, pilih bahasa di bagian atas jendela AirMic. Di ponsel, AirMic mengikuti bahasa sistem. Mulai Android 13, Anda bisa mengubahnya lewat Setelan → Aplikasi → AirMic → Bahasa.

AirMic otomatis mengikuti tema terang atau gelap di tiap perangkat. Tema ponsel dan PC boleh berbeda.

Berkas EXE untuk Windows sudah menyertakan Python beserta pustaka yang diperlukan. Anda tidak perlu memasang Python atau menjalankan perintah apa pun.

## Siapkan Windows untuk panggilan

Lewati langkah ini jika Anda hanya menggunakan siaran lokal di OBS atau sudah memasang klien USB/IP. Sebelum memasang klien, buat titik pemulihan Windows dan tunggu sampai transfer berkas ke atau dari drive USB selesai. Selama pemasangan, Windows memulai ulang USB Root Hub (USB 3.0) sehingga perangkat yang terhubung bisa terputus sesaat.

Unduh pemasang x64 yang ditandatangani secara digital dari halaman [usbip-win2 0.9.8.1](https://github.com/vadimgrn/usbip-win2/releases/tag/v.0.9.8.1) secara terpisah. Jalankan sebagai administrator, lalu pilih `Main Files` dan `Client`. Mulai ulang PC jika diminta oleh Windows.

## Hubungkan ponsel ke PC

1. Sambungkan kedua perangkat ke jaringan rumah yang sama dan tepercaya. Buka `AirMic.exe` di PC. Versi ini belum ditandatangani secara digital. Saat firewall meminta izin, izinkan akses hanya untuk jaringan privat.
2. Salin `AirMic.apk` ke ponsel lewat USB, lalu buka berkasnya. Jika Anda memberi aplikasi pengelola berkas izin untuk memasang aplikasi, cabut kembali izin itu setelah selesai. Anda juga bisa mengeklik **Unduh aplikasi Android** dan memindai kode dengan kamera ponsel. Tautan sementara ini memakai HTTP tanpa enkripsi. Setelah mengunduh, klik **Kembali ke koneksi**.
3. Di AirMic pada ponsel, ketuk **Pindai QR penyandingan**. Izinkan akses kamera, pindai kode penyandingan dan cocokkan alamat PC. Rahasiakan kode ini.
4. Ketuk **Aktifkan mikrofon** dan izinkan akses mikrofon. Coba bicara dan lihat apakah kedua indikator bergerak. Aktifkan notifikasi untuk menggunakan tombol **Bisukan** dan **Hentikan**. Tombol kedua menghentikan penggunaan mikrofon.

## Coba lakukan panggilan

Setiap kali membuka AirMic di PC, pilih **Mikrofon USB AirMic** di bagian **Keluaran audio**. Di aplikasi panggilan, pilih `Line (AirMic)` sebagai mikrofon. Terkadang Windows menambahkan nomor pada namanya, misalnya `Line (2- AirMic)`. Tetap gunakan headphone atau speaker yang biasa Anda pakai untuk mendengarkan.

Bicaralah sambil mengamati indikator mikrofon di aplikasi panggilan. Bisukan mikrofon di ponsel, pastikan indikatornya turun, lalu aktifkan kembali. Jika mikrofon tidak muncul, klik **Segarkan** di AirMic dan buka kembali daftar mikrofon di aplikasi panggilan.

OBS bisa digunakan tanpa driver tambahan. Klik **Salin URL siaran lokal** dan tempel tautannya di sumber media setelah menghapus centang pada opsi berkas lokal.

## Sesuaikan mikrofon

Jika ponsel diletakkan di meja, coba **Bebas genggam** di **Setelan mikrofon**. Untuk memakai mikrofon earbud, hubungkan earbud ke ponsel, aktifkan panggilan Bluetooth dan pilih perangkat di **Input**. Jika masih gagal tersambung, buka ulang AirMic di PC dan pindai kode baru.

Kode dan terjemahan AirMic dibuat dengan OpenAI Codex atas arahan manusia. Terjemahannya belum ditinjau secara independen oleh penutur asli.
