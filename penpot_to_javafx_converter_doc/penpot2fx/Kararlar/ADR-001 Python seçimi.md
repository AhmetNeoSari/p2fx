---
durum: kabul
tarih: 2026-12-26
---
# ADR-001 Python seçimi

## Bağlam
SPEC Bölüm 8 aracın dilini Python 3.12 olarak koyuyor. Hedef makinede (RHEL 8.5) Python 3.12 kurulu, Python taşınmıyor.

## Karar
- Python 3.12, `src/` düzeni, paket `penpot2fx`, komut `p2fx` (`pyproject.toml` → `project.scripts`).
- Her yerde açıkça `python3.12`; sistem `python3`'üne güvenilmez.
- Geliştirmede `.venv`, conda dışı bir yorumlayıcıyla kurulur: `~/.local/bin/python3.12` (uv'nin yönettiği CPython 3.12.16).
- Bağımlılıklar: `jinja2`, `pydantic`, `PyYAML`, `zstandard`, `Pillow`; geliştirme için `pytest`, `ruff`, `mypy`. CLI için `argparse`.
- Tam sürümler `requirements.txt` ve `requirements-dev.txt` içinde, geçişli bağımlılıklar dahil.

## Sonuçlar
- Bütün sabit sürümlerin `manylinux_2_28` veya altı wheel'i var (Stage 0'da `pip download` ile denendi). `.so` glibc denetimi Stage 11'de.
- mypy `strict` modda çalışır.
