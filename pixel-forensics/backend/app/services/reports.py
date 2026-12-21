import io
import json
import textwrap

from fastapi import Response
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas

from app.core.config import ART, DERIVED, ORIGINAL
from app.services.images import decode, encode, resize


def export(data, fmt, read):
    pdf = fmt == "pdf"
    encoded = json.dumps(data, ensure_ascii=False, indent=2)
    if not pdf:
        return Response(
            encoded,
            media_type="application/json",
            headers={"Content-Disposition": "attachment; filename=pixel-report.json"},
        )
    buf = io.BytesIO()
    doc = Canvas(buf, pagesize=(595, 842))
    doc.setTitle("Pixel Forensics | Evidence report")

    def page(title):
        doc.setFillColorRGB(0.3, 0.39, 0.81)
        doc.rect(38, 812, 42, 4, stroke=0, fill=1)
        doc.setFont("Helvetica", 9)
        doc.drawString(
            38, 29, "PIXEL FORENSICS     /     Private report   ·   Evidence does not prove origin"
        )
        doc.drawRightString(557, 29, f"{doc.getPageNumber():02}")
        doc.setFillColorRGB(0.13, 0.19, 0.34)
        doc.setFont("Helvetica-Bold", 16)
        doc.drawString(38, 790, "PIXEL FORENSICS    /    " + title)
        doc.setFont("Helvetica", 10)

    def picture(bucket, path, title):
        page(title)
        image = ImageReader(
            io.BytesIO(encode(resize(decode(read(bucket, path), mask=bucket != ORIGINAL)[0], 1200)))
        )
        doc.drawImage(image, 38, 90, width=515, height=660, preserveAspectRatio=True)
        doc.showPage()

    def text(title, body):
        y = 753
        page(title)
        for line in body.splitlines():
            for sub in textwrap.wrap(line, 85) or [""]:
                if y < 52:
                    doc.showPage()
                    page(title)
                    y = 753
                doc.drawString(38, y, sub)
                y -= 14
        doc.showPage()

    asset = data["original"]

    def describe(fields):
        lines = []
        for key, value in fields.items():
            label = key.replace("_", " ").capitalize()
            if isinstance(value, dict):
                lines.append("\n" + label.upper())
                lines.append(describe(value))
            elif value is not None:
                if isinstance(value, list):
                    value = ", ".join(map(str, value)) or "None"
                lines.append(f"{label}: {value}")
        return "\n".join(lines)

    summary = data["job"].get("summary") or data["job"]["output"]["manifest"]
    text(
        "Report",
        f"{asset['original_filename']}   /   {asset['image_width']} x {asset['image_height']}   /   {asset['image_format']}\n"
        + "Completed: "
        + data["job"]["completed_at"]
        + "\nJob: "
        + data["job"]["id"]
        + "\n\n"
        + describe({k: v for k, v in summary.items() if k != "provenance"}),
    )
    text("Source record", describe(data.get("provenance") or summary["provenance"]))
    picture(ORIGINAL, asset["storage_path"], "Original")
    for m in data.get("modules", []):
        text(
            m["module_name"],
            "\n".join(
                [
                    m["status"],
                    m["methodology"]["description"],
                    *m["limitations"],
                    describe(m["measurements"]["values"]),
                    str(m["processing_time_ms"]) + " ms",
                ]
            ),
        )
        for name, path in m["visualization_paths"].items():
            picture(ART, path, m["module_name"] + " / " + name)
    if "output" in data["job"]:
        output = data["job"]["output"]
        picture(ART if data["job"]["preview"] else DERIVED, output["path"], "Restored")
        picture(ART, output["difference"], "Difference")
    doc.save()
    return Response(
        buf.getvalue(),
        media_type="application/pdf",
        headers={"Content-Disposition": "attachment; filename=pixel-report.pdf"},
    )
