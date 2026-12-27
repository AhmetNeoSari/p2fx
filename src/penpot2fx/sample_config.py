"""The commented `p2fx.yaml` written once into a new project (SPEC 3.3).

The file is the user's: it is written only when missing and never touched again. It must
parse back into the same meaning the design already has (tested).
"""

from __future__ import annotations

import json

from penpot2fx import ir
from penpot2fx.naming import Role


def _q(value: str) -> str:
    """A YAML scalar: JSON strings are valid double-quoted YAML."""
    return json.dumps(value, ensure_ascii=False)


def _type_text(field: ir.FieldSpec) -> str:
    if field.type is None:
        return "String"
    if field.type.is_enum:
        return f"enum[{', '.join(field.type.enum_values)}]"
    return field.type.render()


def render_sample_config(design: ir.Design) -> str:
    p = design.project
    lines = [
        "# p2fx.yaml: bu dosya sizindir. p2fx yalnızca yoksa oluşturur, sonra dokunmaz.",
        "# Tasarımın ifade edemediği bilgiler buraya girer (SPEC 3.3). Hatalı bir anahtar",
        "# satır numarasıyla bildirilir. Yorum satırlarını açarak başlayabilirsiniz.",
        "",
        "project:",
        f"  groupId: {_q(p.group_id)}",
        f"  artifactId: {_q(p.artifact_id)}",
        f"  package: {_q(p.package)}",
        f"  javafxVersion: {_q(p.javafx_version)}",
        "  # javafxSdk: /yol/javafx-sdk-17     # JavaFX'i Maven yerine klasörden almak için",
        f"  startScreen: {_q(p.start_screen)}",
        "",
        "# fonts:                              # tasarımdaki yazı tipleri ve klasörleri",
    ]
    for family in sorted({f.family for f in design.fonts}):
        lines.append(f"#   {family}: fonts/")
    lines += [
        "",
        "# types:                              # ekranlar arası paylaşılan veri sınıfları",
        "#   Order: { id: long, customer: String, total: BigDecimal }",
    ]
    for spec in design.types:
        members = ", ".join(f"{f.name}: {f.type.render()}" for f in spec.fields)
        lines.append(f"#   {spec.name}: {{ {members} }}   # şu an tanımlı")
    lines += ["", "screens:" if design.screens else "screens: {}"]
    for screen in design.screens:
        body: list[str] = []
        actions = [a for a in screen.actions if a.kind is not ir.ActionKind.NAVIGATION]
        if actions:
            body.append("    actions:")
            for action in actions:
                key = _action_key(screen, action)
                body.append(f"      {key}:")
                kind = f"        kind: {action.kind.value}"
                body.append(f"{kind:<40}# backend | local | command | navigation")
                if _is_state_command(screen, action):
                    continue  # switch / status: the value is the request, state comes back
                request = ", ".join(f.name for f in action.request)
                body.append(f"        # request: [{request}]")
                if action.response:
                    members = ", ".join(f"{f.name}: {_q(f.type.render())}" for f in action.response)
                    body.append(f"        response: {{ {members} }}")
                else:
                    body.append("        # response: { displayName: String }")
                if action.on_success:
                    body.append(f"        onSuccess: {_q(action.on_success)}")
                else:
                    body.append("        # onSuccess: BaşkaEkran")
        states = [f for f in screen.fields if f.kind is ir.FieldKind.STATE]
        if states:
            body.append(
                "    # state:                          # backend'in ittiği değerler (ADR-005)"
            )
            for field in states:
                body.append(
                    f"    #   {field.java_name}: {{ type: {_q(_type_text(field))}, "
                    f"update: {field.update or 'event'}, maxRate: {field.max_rate or 30} }}"
                )
        collections = [f for f in screen.fields if f.kind is ir.FieldKind.COLLECTION]
        if collections:
            body.append("    # collections:")
            for field in collections:
                body.append(f"    #   {field.java_name}: {{ item: Order, source: orders }}")
        if screen.dialog:
            body.append(
                "    # window: modal                   # ayrı pencere: modal | modeless "
                "(yoksa ekranın üstünde)"
            )
        body.append("    # load:                           # ekran açılınca çağrılır")
        body.append('    #   response: { orders: "List<Order>" }')
        has_content = any(not line.lstrip().startswith("#") for line in body)
        lines.append(f"  {screen.name}:" if has_content else f"  {screen.name}: {{}}")
        lines.extend(body)
    lines += [
        "",
        "# overrides:                          # katman adını değiştirmeden rol verme",
        '#   "Dashboard/Rectangle 12": { role: button, id: refresh }',
        '#   "id:<şekil kimliği>": { role: screen, id: SalesDashboard }',
        '#   "Sayfa/id:<şekil kimliği>": { role: dialog, id: Filters }  # kopya sayfalarda',
    ]
    return "\n".join(lines) + "\n"


def _action_key(screen: ir.Screen, action: ir.ActionSpec) -> str:
    """The yaml key is the control's id, not the generated method name."""
    node_id = action.node_ids[0]
    for node in screen.root.walk():
        if node.id == node_id and node.java_name:
            return node.java_name
    return action.java_name


def _is_state_command(screen: ir.Screen, action: ir.ActionSpec) -> bool:
    node_id = action.node_ids[0]
    return any(
        node.id == node_id and node.role in (Role.STATUS, Role.SWITCH)
        for node in screen.root.walk()
    )
