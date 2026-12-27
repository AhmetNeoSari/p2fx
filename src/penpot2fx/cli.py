"""Command line interface (SPEC 7). Uses argparse only."""

from __future__ import annotations

import argparse
import difflib
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from penpot2fx import __version__, lint, writer
from penpot2fx.analyzer import analyze, render_screen_summary
from penpot2fx.config import ConfigError, ConfigFile, load_config
from penpot2fx.diagnostics import Diagnostic, Diagnostics, Severity
from penpot2fx.errors import ExitCode, NotImplementedYetError, P2fxError
from penpot2fx.generators import GenerationError, OutputFile, Owner, build_project
from penpot2fx.inspect import render_inspect
from penpot2fx.reader import read_package
from penpot2fx.regen import Regeneration, aliases_from_lock, compare, pins_from_lock
from penpot2fx.rules import render_rules
from penpot2fx.sample_config import render_sample_config

Handler = Callable[[argparse.Namespace], int]


def _stub(command: str, stage: int) -> Handler:
    def handler(_args: argparse.Namespace) -> int:
        raise NotImplementedYetError(command, stage)

    return handler


def _add_design_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "design", type=Path, metavar="TASARIM.penpot", help="Penpot dışa aktarım dosyası"
    )


def _add_file_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--file",
        metavar="DOSYA",
        help="Çok dosyalı pakette ekranları üretecek dosya (ad ya da kimlik)",
    )


def _add_config_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--config",
        type=Path,
        metavar="p2fx.yaml",
        help="Ayar dosyası (overrides, eylemler, state); verilmezse varsayılanlar",
    )


def _load_config(path: Path | None) -> ConfigFile:
    if path is not None and not path.is_file():
        raise ConfigError(f"ayar dosyası bulunamadı: {path}")
    return load_config(path)


def _inspect(args: argparse.Namespace) -> int:
    config = _load_config(args.config)
    package = read_package(args.design)
    main_id: str | None
    try:
        main_id = package.main_file(args.file).id
    except P2fxError:
        if args.file is not None:
            raise
        main_id = None
    sys.stdout.write(render_inspect(package, main_id))
    if main_id is not None:
        sys.stdout.write("\n" + render_screen_summary(analyze(package, config, main_id)))
    return int(ExitCode.OK)


def _lint(args: argparse.Namespace) -> int:
    config = _load_config(args.config)
    package = read_package(args.design)
    analysis = analyze(package, config, args.file)
    items = lint.collect(analysis, package.diagnostics)
    if args.format == "prompt":
        sys.stdout.write(lint.render_prompt(analysis, items))
    else:
        sys.stdout.write(lint.render_text(analysis, items))
    return lint.exit_code(items, strict=args.strict)


@dataclass
class _Prepared:
    out: Path
    plan: writer.WritePlan
    findings: list[Diagnostic]
    regeneration: Regeneration
    screens: list[str]


def _prepare(args: argparse.Namespace) -> _Prepared | int:
    """Shared by generate and diff: everything up to the write plan, nothing written."""
    out: Path = args.out
    config_path = out / "p2fx.yaml"
    config = load_config(config_path)
    lock = writer.read_lock(out) if out.is_dir() else None
    package = read_package(args.design)
    analysis = analyze(
        package,
        config,
        args.file,
        pins=pins_from_lock(lock),
        accept_renames=args.accept_renames,
        aliases=aliases_from_lock(lock),
    )
    findings = lint.collect(analysis, package.diagnostics)
    errors = [d for d in findings if d.severity is Severity.ERROR]
    if errors:
        for item in errors:
            print(item.render(), file=sys.stderr)
        print(
            f"p2fx: {len(errors)} hata var; hiçbir şey yazılmadı (ayrıntı: p2fx lint).",
            file=sys.stderr,
        )
        return int(ExitCode.USER_ERROR)
    names = Diagnostics()
    try:
        generated = build_project(analysis.design, names)
    except GenerationError:
        for item in names:
            print(item.render(), file=sys.stderr)
        print("p2fx: Java adları çakışıyor; hiçbir şey yazılmadı.", file=sys.stderr)
        return int(ExitCode.USER_ERROR)
    regeneration = compare(
        lock,
        out,
        ids=generated.ids,
        names=generated.names,
        user_files=generated.user_files,
        renames=analysis.renames,
        accepted=args.accept_renames,
    )
    files = generated.with_report(
        findings, analysis.penpot_file.name, regeneration.render_markdown()
    )
    if not config_path.exists():
        files.append(OutputFile("p2fx.yaml", render_sample_config(analysis.design), Owner.USER))
    extra = {
        "names": sorted(generated.names),
        "user_files": sorted(generated.user_files),
        "vanished": regeneration.vanished,
        "aliases": [f"{key}={old}" for key, old in analysis.aliases.items()],
    }
    result = writer.plan(out, files, generated.ids, force=args.force, extra=extra)
    screens = [s.name for s in analysis.design.screens]
    return _Prepared(out, result, findings, regeneration, screens)


def _exit(prepared: _Prepared, strict: bool) -> int:
    for item in prepared.findings:
        if item.code == "rename-yaml":
            print(item.render())
    warnings = sum(1 for d in prepared.findings if d.severity is Severity.WARNING)
    if warnings:
        print(f"{warnings} uyarı var (ayrıntı: raporda ya da p2fx lint).")
    return int(ExitCode.WARNINGS) if strict and warnings else int(ExitCode.OK)


def _generate(args: argparse.Namespace) -> int:
    prepared = _prepare(args)
    if isinstance(prepared, int):
        return prepared
    result = prepared.plan
    writer.apply(result)
    out = prepared.out
    print(
        f"{out}: {len(result.write)} dosya yazıldı, {len(result.unchanged)} değişmedi, "
        f"{len(result.delete)} silindi, {len(result.user_kept)} kullanıcı dosyasına dokunulmadı."
    )
    print(f"Ekranlar: {', '.join(prepared.screens)}. Rapor: {out / 'p2fx-report.md'}")
    for line in prepared.regeneration.render_text():
        print(line)
    return _exit(prepared, args.strict)


def _diff(args: argparse.Namespace) -> int:
    prepared = _prepare(args)
    if isinstance(prepared, int):
        return prepared
    result = prepared.plan
    out = prepared.out
    changes = [
        (item.path, "+" if not (out / item.path).exists() else "~", item.owner)
        for item in result.write
    ]
    changes += [(path, "-", Owner.GENERATED) for path in result.delete]
    if not changes and not result.modified:
        print(f"{out}: değişiklik yok.")
    else:
        print(f"{out}: {len(changes)} dosya değişecek (yazılmadı):")
        for path, mark, owner in sorted(changes):
            note = " (kullanıcı dosyası, yalnızca yoksa yazılır)" if owner is Owner.USER else ""
            print(f"  {mark} {path}{note}")
    if result.modified:
        print("Elle değiştirilmiş üretilmiş dosyalar (generate duracak; --force ezer):")
        for path in result.modified:
            print(f"  ! {path}")
    for line in prepared.regeneration.render_text(dry_run=True):
        print(line)
    if args.patch:
        for item in sorted(result.write, key=lambda f: f.path):
            target = out / item.path
            if isinstance(item.content, bytes):
                print(f"İkili dosya değişti: {item.path}")
                continue
            before = target.read_text(encoding="utf-8", errors="replace") if target.exists() else ""
            sys.stdout.writelines(
                difflib.unified_diff(
                    before.splitlines(keepends=True),
                    item.content.splitlines(keepends=True),
                    f"a/{item.path}",
                    f"b/{item.path}",
                )
            )
        for path in result.delete:
            before = (out / path).read_text(encoding="utf-8", errors="replace")
            sys.stdout.writelines(
                difflib.unified_diff(before.splitlines(keepends=True), [], f"a/{path}", "/dev/null")
            )
    return _exit(prepared, args.strict)


def _rules(_args: argparse.Namespace) -> int:
    sys.stdout.write(render_rules())
    return int(ExitCode.OK)


def _add_out_arg(p: argparse.ArgumentParser, *, required: bool) -> None:
    p.add_argument(
        "--out", type=Path, required=required, metavar="KLASÖR", help="Üretilen JavaFX projesi"
    )


class _Parser(argparse.ArgumentParser):
    """Usage errors exit with 1 (user error); argparse's default 2 means "warnings" here."""

    def error(self, message: str) -> NoReturn:
        self.print_usage(sys.stderr)
        self.exit(int(ExitCode.USER_ERROR), f"{self.prog}: hata: {message}\n")


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(
        prog="p2fx",
        description="Penpot tasarımını (.penpot) MVVM mimarisinde Java 11 / JavaFX projesine "
        "dönüştürür. Dönüştürme sırasında ağa bağlanılmaz.",
        epilog="Çıkış kodları: 0 başarılı, 1 kullanıcı hatası, 2 uyarılı (--strict), 3 iç hata.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="KOMUT", required=True)

    p = sub.add_parser("inspect", help="Sayfa, ekran, rol ve token özeti")
    _add_design_arg(p)
    _add_file_arg(p)
    _add_config_arg(p)
    p.set_defaults(handler=_inspect)

    p = sub.add_parser("lint", help="Tasarım sorunları ve düzeltme önerileri")
    _add_design_arg(p)
    p.add_argument(
        "--format",
        choices=["text", "prompt"],
        default="text",
        help="prompt: Penpot'a bağlı modele yapıştırılabilecek talimat metni",
    )
    p.add_argument("--strict", action="store_true", help="Uyarı varsa 2 ile çık")
    _add_file_arg(p)
    _add_config_arg(p)
    p.set_defaults(handler=_lint)

    p = sub.add_parser("generate", help="JavaFX projesini üret veya güncelle")
    _add_design_arg(p)
    _add_out_arg(p, required=True)
    _add_file_arg(p)
    p.add_argument("--force", action="store_true", help="Elle değiştirilmiş üretilmiş dosyaları ez")
    p.add_argument(
        "--accept-renames", action="store_true", help="Katman adı değişikliklerini uygula"
    )
    p.add_argument("--strict", action="store_true", help="Uyarı varsa 2 ile çık")
    p.set_defaults(handler=_generate)

    p = sub.add_parser("diff", help="Yazmadan neyin değişeceğini göster")
    _add_design_arg(p)
    _add_out_arg(p, required=True)
    _add_file_arg(p)
    p.add_argument("--force", action="store_true", help="generate --force ile aynı plan")
    p.add_argument(
        "--accept-renames", action="store_true", help="Adlandırmalar uygulanırsa ne değişir"
    )
    p.add_argument("--patch", action="store_true", help="Satır satır farkı da göster")
    p.add_argument("--strict", action="store_true", help="Uyarı varsa 2 ile çık")
    p.set_defaults(handler=_diff)

    p = sub.add_parser("verify", help="Derle, testleri ve görsel karşılaştırmayı çalıştır")
    _add_out_arg(p, required=True)
    p.set_defaults(handler=_stub("verify", 10))

    p = sub.add_parser("rules", help="Penpot'taki yapay zekâ için tasarım kuralları metni")
    p.set_defaults(handler=_rules)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handler: Handler = args.handler
    try:
        return handler(args)
    except P2fxError as exc:
        print(f"p2fx: hata: {exc}", file=sys.stderr)
        return int(exc.exit_code)
    except Exception as exc:  # internal error: never silent, show the type
        print(f"p2fx: iç hata: {type(exc).__name__}: {exc}", file=sys.stderr)
        return int(ExitCode.INTERNAL_ERROR)
