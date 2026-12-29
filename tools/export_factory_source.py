"""Interactive local export for a validated, reviewed source-only manifest."""
import argparse
from pathlib import Path
import sqlite3

from yaa_lite.config import data_dir
from yaa_lite.factory.contract import BuildState, MAX_MANIFEST_BYTES, parse_manifest
from yaa_lite.factory.source_delivery import deliver_source, preview_source


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--reconcile", action="store_true",
                        help="Check an interrupted export without writing the ZIP again")
    args = parser.parse_args(argv)
    try:
        with args.manifest.open("rb") as source:
            manifest = parse_manifest(source.read(MAX_MANIFEST_BYTES + 1))
        preview = preview_source(manifest, args.directory)
        print("قالب Python CLI | أرشيف مصدر فقط | لن يجري تنفيذ الكود")
        print("الوجهة", ascii(str(preview.destination)))
        print("حجم الأرشيف بالبايت", preview.size)
        print("SHA-256", preview.archive_sha256)
        print("معرّف الطلب", preview.request_id)
        action = "تحقّق من الملف الموجود فقط" if args.reconcile else "احفظ دون استبدال ملف سابق"
        if input(f"{action}. اكتب نعم للموافقة أو اضغط Enter للإلغاء  ").strip() != "نعم":
            print("أُلغي الطلب.")
            return 1
        state = deliver_source(manifest, args.directory, data_dir() / "factory-source.sqlite3",
                               approved_id=preview.request_id, reconcile=args.reconcile)
    except (EOFError, KeyboardInterrupt):
        print("توقّف الطلب. افحص الوجهة قبل إعادة المحاولة.")
        return 1
    except (OSError, ValueError, sqlite3.Error) as exc:
        print("تعذر تأكيد الأرشيف. افحص الملف والوجهة وسجل الطلب.", type(exc).__name__)
        return 2
    if state != BuildState.SUCCEEDED:
        print("النتيجة غير محسومة. بعد توقف الطلب السابق استخدم --reconcile للتحقّق فقط.")
        return 2
    print("تم التحقّق من الأرشيف.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
