---
durum: tamam
stage: 0
---
# Stage 00 - Temel

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
Yapı, `.venv`, lint, test, `CLAUDE.md`, vault, sürümlerin doğrulanması.

## Görevler
- [x] SPEC.md okundu, Bölüm 9.1 güncel ("Python 3.12 hedefte kurulu")
- [x] Ortam incelendi → [[Geliştirme ortamı]]
- [x] Açık sorular soruldu, cevaplar → [[ADR-002 Hedef ortam ve açık soruların cevapları]]
- [x] `.gitignore` (ilk commit'ten önce)
- [x] `CLAUDE.md`
- [x] Vault iskeleti, yol haritası, aşama notları
- [x] `.venv` conda dışı python3.12 ile; `requirements*.txt` tam sürümle
- [x] manylinux_2_28 wheel indirme denemesi (23 paket, hepsi uygun)
- [x] `src/penpot2fx` iskeleti, `p2fx` CLI (komutlar taslak), çıkış kodları
- [x] pytest, ruff, mypy (strict) yapılandırması ve testler
- [x] JavaFX sürümü sabitlendi: 17.0.21 → `src/penpot2fx/versions.py`
- [x] JDK 11 + Maven + JavaFX 17.0.21 derleme denemesi
- [x] `stage-0` etiketi

## Kabul ölçütleri
`pytest` ve `p2fx --help` çalışır

## Sonuç
Kabul ölçütü çalıştırılarak gösterildi (2026-12-26):

- `env -u PYTHONPATH .venv/bin/pytest` → 22 passed
- `env -u PYTHONPATH .venv/bin/p2fx --help` → altı komutu listeler, çıkış 0
- `ruff check .`, `ruff format --check .`, `mypy` (strict) temiz

Komutlar `rules` dahil taslaktır: "henüz uygulanmadı (Stage N)" der, 3 ile çıkar. Kullanım hatası 1 ile çıkar → [[ADR-004 Kullanım hatası çıkış kodu]].

## İlgili commit'ler
Etiket `stage-0`. `git log stage-0` ile görülebilir.
