---
durum: kabul
tarih: 2026-12-26
---
# ADR-003 Kurulum ve derleme arka ucu

## Bağlam
`p2fx` komutu için paketin kurulması (`pip install -e .`) gerekiyor. pip varsayılan olarak derleme arka ucunu (setuptools) internetten indiren yalıtılmış bir ortam açar; hedefte internet yok.

## Karar
- Derleme arka ucu `setuptools`, sürümü `requirements.txt` içinde sabit.
- Kurulum sırası: önce `pip install -r requirements-dev.txt` (hedefte `--no-index --find-links wheel`), sonra `pip install --no-build-isolation --no-deps -e .`.
- Böylece `wheel/` klasörü tek başına yeterli olur.

## Sonuç
`setuptools` çalışma zamanı listesinde görünür; bu bilinçli bir tercih (dosyadaki yorumda yazıyor).
