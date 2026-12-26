---
durum: kabul
tarih: 2026-12-26
---
# ADR-004 Kullanım hatası çıkış kodu

## Bağlam
argparse yanlış kullanımda 2 ile çıkar. SPEC Bölüm 7'de 2 "uyarılı (`--strict`)" demek.

## Karar
- Kullanım hatası 1 ile çıkar (kullanıcı hatası). `src/penpot2fx/cli.py` → `_Parser.error`.
- Henüz uygulanmamış komutlar "henüz uygulanmadı (Stage N)" der ve 3 ile çıkar (araç bu işi yapamıyor; kullanıcının düzeltebileceği bir şey yok).
- Beklenmeyen istisna yakalanır, türüyle birlikte yazılır, 3 ile çıkar.
