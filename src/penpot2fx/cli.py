"""Command line interface (SPEC 7). Uses argparse only."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import NoReturn

from penpot2fx import __version__
from penpot2fx.errors import ExitCode, NotImplementedYetError, P2fxError
from penpot2fx.inspect import render_inspect
from penpot2fx.reader import read_package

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


def _inspect(args: argparse.Namespace) -> int:
    package = read_package(args.design)
    main_id: str | None
    try:
        main_id = package.main_file(args.file).id
    except P2fxError:
        if args.file is not None:
            raise
        main_id = None
    sys.stdout.write(render_inspect(package, main_id))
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
    p.set_defaults(handler=_stub("lint", 2))

    p = sub.add_parser("generate", help="JavaFX projesini üret veya güncelle")
    _add_design_arg(p)
    _add_out_arg(p, required=True)
    _add_file_arg(p)
    p.add_argument("--force", action="store_true", help="Elle değiştirilmiş üretilmiş dosyaları ez")
    p.add_argument(
        "--accept-renames", action="store_true", help="Katman adı değişikliklerini uygula"
    )
    p.add_argument("--strict", action="store_true", help="Uyarı varsa 2 ile çık")
    p.set_defaults(handler=_stub("generate", 3))

    p = sub.add_parser("diff", help="Yazmadan neyin değişeceğini göster")
    _add_design_arg(p)
    _add_out_arg(p, required=True)
    p.set_defaults(handler=_stub("diff", 4))

    p = sub.add_parser("verify", help="Derle, testleri ve görsel karşılaştırmayı çalıştır")
    _add_out_arg(p, required=True)
    p.set_defaults(handler=_stub("verify", 10))

    p = sub.add_parser("rules", help="Penpot'taki yapay zekâ için tasarım kuralları metni")
    p.set_defaults(handler=_stub("rules", 2))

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
