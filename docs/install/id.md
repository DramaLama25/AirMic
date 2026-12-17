# Jadikan ponsel sebagai mikrofon di Windows

Gunakan Windows 11 x64 dan Android 8 atau yang lebih baru. Di PC, pilih bahasa di bagian atas jendela AirMic. Di ponsel, AirMic mengikuti bahasa sistem. Mulai Android 13, Anda bisa mengubahnya lewat Setelan → Aplikasi → AirMic → Bahasa.

AirMic otomatis mengikuti tema terang atau gelap di tiap perangkat. Tema ponsel dan PC boleh berbeda.

Berkas EXE untuk Windows sudah menyertakan Python beserta pustaka yang diperlukan. Anda tidak perlu memasang Python atau menjalankan perintah apa pun.

## Hubungkan ponsel ke PC

1. Sambungkan kedua perangkat ke jaringan rumah yang sama dan tepercaya. Buka `AirMic.exe` di PC. Versi ini belum ditandatangani secara digital. Saat firewall meminta izin, izinkan akses hanya untuk jaringan privat.
2. Salin `AirMic.apk` ke ponsel lewat USB, lalu buka berkasnya. Jika Anda memberi aplikasi pengelola berkas izin untuk memasang aplikasi, cabut kembali izin itu setelah selesai. Anda juga bisa mengeklik **Unduh aplikasi Android** dan memindai kode dengan kamera ponsel. Tautan sementara ini memakai HTTP tanpa enkripsi. Setelah mengunduh, klik **Kembali ke koneksi**.
3. Di AirMic pada ponsel, ketuk **Pindai QR penyandingan**. Izinkan akses kamera, pindai kode penyandingan dan cocokkan alamat PC. Rahasiakan kode ini.
4. Ketuk **Aktifkan mikrofon** dan izinkan akses mikrofon. Coba bicara dan lihat apakah kedua indikator bergerak. Aktifkan notifikasi untuk menggunakan tombol **Bisukan** dan **Hentikan**. Tombol kedua menghentikan penggunaan mikrofon.

## Coba lakukan panggilan

Jika sudah punya kabel audio virtual, gunakan kabel itu. Jika belum, klik **Siapkan mikrofon Windows** untuk memasang [VAC Lite](https://vac.muzychenko.net/en/download.htm). Driver berkode tertutup ini gratis khusus untuk penggunaan pribadi di rumah yang tidak menghasilkan pendapatan. Periksa kembali speaker bawaan Windows setelah pemasangan.

Pilih **Line 1 (Virtual Audio Cable)** pada **Keluaran audio** di AirMic dan sebagai **mikrofon** di aplikasi panggilan. Dengarkan suara lawan bicara lewat speaker atau headphone. Jika indikator bergerak tetapi suara tidak terdengar saat pengujian, tutup aplikasi lain yang memakai kabel tersebut lalu klik **Segarkan**.

OBS bisa digunakan tanpa driver tambahan. Klik **Salin URL siaran lokal** dan tempel tautannya di sumber media setelah menghapus centang pada opsi berkas lokal.

## Sesuaikan mikrofon

Jika ponsel diletakkan di meja, coba **Bebas genggam** di **Setelan mikrofon**. Untuk memakai mikrofon earbud, hubungkan earbud ke ponsel, aktifkan panggilan Bluetooth dan pilih perangkat di **Input**. Jika masih gagal tersambung, buka ulang AirMic di PC dan pindai kode baru.

Kode dan terjemahan AirMic dibuat dengan OpenAI Codex atas arahan manusia. Terjemahannya belum ditinjau secara independen oleh penutur asli.
