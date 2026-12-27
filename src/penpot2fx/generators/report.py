"""`p2fx-report.md`: what was generated, what the backend must do, what was not converted."""

from __future__ import annotations

from penpot2fx.diagnostics import Diagnostic, Severity
from penpot2fx.generators.files import GENERATED_NOTE
from penpot2fx.generators.fxml import Note, group_notes
from penpot2fx.generators.javamodel import JProject

_KIND = {"backend": "backend", "command": "komut", "navigation": "gezinme", "local": "yerel"}


def _grouped(items: list[Diagnostic], shown: int = 3) -> list[str]:
    """One line per diagnostic code; repeated findings list only their first places."""
    groups: dict[tuple[str, str], list[Diagnostic]] = {}
    for d in items:
        groups.setdefault((d.severity.value, d.code), []).append(d)
    lines = []
    for group in groups.values():
        if len(group) == 1:
            lines.append(f"- {group[0].render()}")
            continue
        first = group[0]
        places = "; ".join(d.location for d in group[:shown] if d.location)
        more = f" ve {len(group) - shown} yer daha" if len(group) > shown else ""
        hint = f" → {first.hint}" if first.hint else ""
        where = f" Yerler: {places}{more}" if places else ""
        lines.append(
            f"- {first.severity.value} ({first.code}, {len(group)} kez): {first.message}{hint}."
            f"{where}"
        )
    return lines


def _next_steps(project: JProject, diagnostics: list[Diagnostic]) -> list[str]:
    """What to do first for this design, most useful first (SPEC 7)."""
    count: dict[str, int] = {}
    for d in diagnostics:
        count[d.code] = count.get(d.code, 0) + 1
    steps = []
    roleless = count.get("interaction-without-role", 0)
    if roleless:
        steps.append(
            f"- {roleless} tıklanabilir öğenin rolü yok, eylemleri çevrilmedi. Penpot'taki modele"
            " `p2fx lint tasarim.penpot --format prompt` çıktısını verin ya da `p2fx.yaml`"
            " `overrides` ile rol verin."
        )
    if count.get("no-layout"):
        steps.append(
            "- Bazı board'larda flex/grid yerleşim yok; pencere büyüyünce içerik yerinde kalır"
            " (Dönüştürülemeyenler bölümü)."
        )
    fonts = sorted(
        {
            d.message.split("'")[1]
            for d in diagnostics
            if d.code == "font-missing" and "'" in d.message
        }
    )
    if fonts:
        steps.append(
            f"- Yazı tipi dosyalarını `fonts/` klasörüne koyun: {', '.join(fonts)}. Yoksa metin"
            " boyutları tasarımdan farklı çıkar."
        )
    screens = project.navigable
    if screens:
        first = screens[0]
        steps.append(
            f"- Ekranları tasarımla karşılaştırın: Penpot'ta board'ları PNG olarak dışa aktarıp"
            f" `reference/` klasörüne koyun (`{first.name}.png` ya da board adıyla"
            f" `{first.screen.board}.png`), sonra `p2fx verify --out .`. Sonuç ve fark"
            " resimleri `verify/` içine yazılır."
        )
        steps.append(
            "- Her ekranın örnek testi var:"
            f" `frontend/src/test/java/.../{first.view_model}Test.java` (JUnit 5, JavaFX'siz)."
            " Bir kez yazılır; değiştirin ya da silin."
        )
    return steps


# Turkish locative suffix after a numeral (Stage 6'da, Stage 7'de), by its last digit
_IN = ("'da", "'de", "'de", "'te", "'te", "'te", "'da", "'de", "'de", "'da")


def render_report(
    project: JProject,
    diagnostics: list[Diagnostic],
    notes: list[Note],
    file_name: str,
    regeneration: list[str] | None = None,
) -> str:
    design = project.design
    a = design.project.artifact_id
    lines = [
        f"<!-- {GENERATED_NOTE} -->",
        "# penpot2fx raporu",
        "",
        f"Tasarım: **{file_name}** · Başlangıç ekranı: **{design.project.start_screen}** · "
        f"Paket: `{project.package}` · JavaFX {design.project.javafx_version}",
        "",
        "Bu dosya her üretimde yeniden yazılır.",
        "",
        "## Çalıştırma",
        "",
        "```bash",
        "mvn -q package                                   # JDK 11 ile; testler de çalışır",
        "p2fx verify --out .                              # derle, test, ekranları karşılaştır",
        f"java -jar app/target/{a}.jar                     # sahte backend (varsayılan)",
        f"java -Dapp.mock.fail=<eylem> -jar app/target/{a}.jar   # eylemin hata vermesi",
        f"java -Dapp.mock.delay=1500 -jar app/target/{a}.jar     # yavaş backend (yükleniyor)",
        f"java -Dapp.mock.empty=load -jar app/target/{a}.jar     # boş tablolar ve listeler",
        f"java -Dapp.backend=real -jar app/target/{a}.jar        # gerçek backend",
        "```",
        "",
        "## Ekranlar",
        "",
        "| Ekran | Tür | Penpot | Alanlar | Eylemler |",
        "|---|---|---|---|---|",
    ]
    for s in project.screens:
        fields = ", ".join(f"`{p.name}`" for p in s.properties) or "-"
        actions = ", ".join(f"`{x.method}` ({_KIND[x.kind.value]})" for x in s.actions) or "-"
        kind = "parça (include)" if s.part else "dialog" if s.screen.dialog else "ekran"
        if s.screen.window:
            kind += " (ayrı pencere, modal)" if s.screen.window == "modal" else " (ayrı pencere)"
        lines.append(
            f"| {s.name} | {kind} | {s.screen.page} / {s.screen.board} | {fields} | {actions} |"
        )
    if regeneration:
        lines += ["", *regeneration]
        if lines[-1] == "":
            lines.pop()
    lines += ["", "## Backend sözleşmesi (`contract` modülü)", ""]
    lines.append(
        'Her metodun varsayılan gövdesi "henüz uygulanmadı" hatası döner. Gerçek uygulamayı '
        "`backend/src/main/java/.../RealBackend.java` içinden verin."
    )
    for s in project.screens:
        lines += ["", f"### `{s.api}`", ""]
        calls = [x for x in s.actions if x.calls_backend]
        for x in calls:
            result = x.response.name if x.response else "Void"
            request = (
                ", ".join(f"`{f.name}: {f.type.text}`" for f in x.request.fields)
                if x.request
                else ""
            )
            response = (
                ", ".join(f"`{f.name}: {f.type.text}`" for f in x.response.fields)
                if x.response
                else ""
            )
            lines.append(
                f"- `CompletionStage<{result}> {x.method}({x.request.name if x.request else ''})`"
                f" ({_KIND[x.kind.value]}). İstek: {request or 'boş'}. Cevap: {response or 'boş'}."
            )
        if s.load:
            lines.append(f"- `CompletionStage<{s.load.name}> load()`: ekran açılınca.")
        if s.listener:
            lines.append(f"- `Subscription subscribe({s.listener})`: canlı değerler:")
            for p in s.state_properties:
                mode = f"stream, en fazla {p.max_rate} Hz" if p.stream else "event"
                lines.append(f"  - `{p.listener_method}({p.value_type.text})` ({mode})")
            for p in s.live_properties:
                lines.append(
                    f"  - `{p.listener_method}(ListChange<{p.value_type.boxed}>)` (satırlar,"
                    f" sırayla, en fazla {p.max_rate} Hz)"
                )
                if s.load and p.field.collection and p.field.collection.source:
                    lines.append(
                        "    - Önce abone olunur, sonra load; load satırları öncekileri ezer."
                    )
        if not calls and not s.load and not s.listener:
            lines.append("- Backend metodu yok.")
    lines += ["", "## Dönüştürülemeyenler ve yaklaşık çevrilenler", ""]
    grouped = group_notes(notes)
    problems = [d for d in diagnostics if d.severity is not Severity.INFO]
    if not grouped and not problems:
        lines.append("Yok.")
    for (category, stage), paths in grouped.items():
        shown = "; ".join(paths[:5]) + (f" ve {len(paths) - 5} yer daha" if len(paths) > 5 else "")
        when = "yaklaşık çevrildi" if stage == 0 else f"Stage {stage}{_IN[stage % 10]} ele alınacak"
        lines.append(f"- {category} ({when}): {len(paths)} yer: {shown}")
    lines += _grouped(problems)
    infos = [d for d in diagnostics if d.severity is Severity.INFO]
    if infos:
        lines += ["", "## Öneriler", ""]
        lines += _grouped(infos)
    lines += ["", "## Sıradaki işler", "", *_next_steps(project, diagnostics)]
    lines += [
        "- Davranışı elle yazılan sınıflara ekleyin: `*ViewModel.java` "
        "(kancalar: `canX`, `onXSuccess`, "
        "`onXFailure`), `*View.java` (`onViewReady`). Bu dosyalara yeniden üretimde dokunulmaz.",
        "- Tasarımın ifade edemediklerini `p2fx.yaml` içine yazın "
        "(istek/cevap alanları, `onSuccess`, `state`).",
        "- Stil düzeltmeleri için `frontend/src/main/resources/overrides.css` en son yüklenir.",
        "- `src/main/generated` ve `generated-resources` altındaki dosyaları elle değiştirmeyin; "
        "değişiklik bir sonraki üretimde durdurulur (`--force` ile ezilir).",
        "",
    ]
    return "\n".join(lines)
