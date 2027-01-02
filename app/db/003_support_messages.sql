-- Jalankan satu kali di database secondlife
-- Menampung pesan "Hubungi Kami" dan "Kirim Masukan".
CREATE TABLE IF NOT EXISTS support_messages (
    id CHAR(36) PRIMARY KEY,
    user_id CHAR(36) NOT NULL,
    kind VARCHAR(20) NOT NULL,      -- contact | feedback
    category VARCHAR(20),           -- khusus feedback: bug | idea | thanks | other
    message TEXT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id)
) ENGINE=InnoDB;
