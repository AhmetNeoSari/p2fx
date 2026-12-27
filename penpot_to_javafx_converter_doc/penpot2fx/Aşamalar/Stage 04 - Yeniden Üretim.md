---
durum: bitti
stage: 4
---
# Stage 04 - Yeniden Üretim

← [[01 Yol Haritası]] · [[00 Ana Sayfa]]

## Amaç
Lock, `diff`, yeniden adlandırma, silme, elle değişiklik koruması.

## Görevler
- [x] `.p2fx/lock.json`: şekil kimliği → Java adı, dosya özetleri
- [x] Geçici klasöre üret, bütün olarak yerine koy
- [x] Elle değişmiş üretilmiş dosya → dur, `--force`
- [x] Yeniden adlandırma raporu, `--accept-renames`
- [x] Silinen eleman / ekran, sahipsiz dosyalar
- [x] `p2fx diff`
- [x] İki kez üretim → `git diff` boş

## Kabul ölçütleri
SPEC Bölüm 6'daki her durumun testi var

## Sonuç
Kabul ölçütü sağlandı (2026-12-27). SPEC 6'nın her durumu `tests/test_regeneration.py` içinde test edildi. Kararlar → [[ADR-009 Yeniden üretim ve yeniden adlandırma]].

| SPEC 6 durumu | Test |
|---|---|
| Lock: şekil kimliği → Java adı, dosya özetleri | `test_lock_maps_shape_ids_to_java_names` |
| Elle değiştirilmiş üretilmiş dosya → dur, `--force` | `test_hand_edited_generated_file` (+ `test_writer`) |
| Katman adı değişti → Java adı kendiliğinden değişmez | `test_rename_keeps_the_java_name_until_accepted` |
| `--accept-renames`, elle yazılmış dosyadaki yerler | `test_diff_shows_what_accepting_would_break_and_writes_nothing`, `test_accepted_rename_applies_new_names_and_reports_user_code`, `test_names_from_overrides_are_not_pinned` |
| Eleman silindi → kod kalkar, `@Override` raporlanır | `test_deleted_element_removes_code_and_reports_the_override` |
| Ekran silindi → kullanıcı dosyaları sahipsiz | `test_deleted_screen_keeps_user_files_as_orphans`, `test_renamed_screen_leaves_user_files_as_orphans` |
| Yazma bütün | `test_errors_write_nothing`, `test_writer::test_failed_move_restores_the_previous_state` |
| İkinci çalıştırma → `git diff` boş | `test_second_run_leaves_git_diff_empty`, `test_nothing_changed_touches_nothing` |
| `p2fx diff` | `test_diff_without_changes_and_with_patch` |

**Gösterilen (komutlarla):**
- `button:login` → `button:signIn`: düz `generate` Java'ya dokunmadı ("Yeniden adlandırma bekliyor").
- `p2fx diff --accept-renames` yeni/silinen sınıfları, `LoginViewModel.java:18: canLogin → canSignIn` ve `p2fx.yaml:6` uyarısını verdi; hiçbir şey yazmadı.
- Kabulden sonra `mvn package` tam o `@Override` satırında düştü, düzeltilince geçti (Java testi: `test_accepted_rename_breaks_only_the_reported_line`).
- Satış panosunda yeniden üretim ve `diff` ~1,3 sn, "değişiklik yok".
- 231 test (java dahil ~60 sn); ruff, ruff format, mypy temiz.

**Yolda bulunanlar:**
- Kabulden sonra yaml eski adı kullanınca bir sonraki üretim hata veriyordu → takma adlar lock'ta tutuluyor (ADR-009 madde 4).
- Test fabrikası kimlikleri sırayla veriyor; araya eklenen şekil sonrakilerin kimliğini kaydırıyordu (gerçek Penpot'ta kimlikler kalıcı UUID). Fabrikada yeni şekiller sona ekleniyor; `remove()` eklendi.
- Kullanıcı ViewModel şablonundaki yorum kancaları andığı için tarama yanlış eşleşme veriyordu → yorum ve metin sabitleri atlanıyor.

## İlgili commit'ler
- `eff025c` feat(analyzer): yeniden adlandırmada Java adını sabitleme
- `f00b138` feat(regen): kaybolan adlar, silinen öğeler ve sahipsiz dosyalar
- `1ecd229` feat(cli): p2fx diff ve SPEC 6 testleri
- etiket `stage-4`
