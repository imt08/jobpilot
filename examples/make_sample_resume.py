"""Builds examples/sample_profile/resumes/backend_resume.docx (a fictional person, for testing)."""
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

OUT = Path(__file__).parent / "sample_profile" / "resumes" / "backend_resume.docx"

doc = Document()
st = doc.styles["Normal"]
st.font.name = "Calibri"
st.font.size = Pt(10.5)
for s in doc.sections:
    s.top_margin = s.bottom_margin = Pt(36)
    s.left_margin = s.right_margin = Pt(42)


def para(text, bold=False, size=None, align=None, style=None, space_after=2):
    p = doc.add_paragraph(style=style)
    r = p.add_run(text)
    r.bold = bold
    if size:
        r.font.size = Pt(size)
    if align:
        p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    return p


def heading(t):
    para(t.upper(), bold=True, size=11.5, space_after=3)


def bullet(t):
    para(t, style="List Bullet", space_after=1)


para("Aarav Mehta", bold=True, size=18, align=WD_ALIGN_PARAGRAPH.CENTER)
para("Bengaluru, India | aarav.mehta.dev@example.com | +91 98765 43210 | linkedin.com/in/aarav-mehta-example | github.com/aarav-example",
     align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)
heading("Summary")
para("Backend engineer with 3.5 years building high-throughput payment and order services in Go and Python. "
     "Comfortable owning services end to end, from design to on-call.", space_after=6)
heading("Experience")
para("Software Engineer II - PayStream Technologies, Bengaluru (Jul 2023 - Present)", bold=True)
bullet("Built the refunds service in Go handling 1.2M refunds/month; cut average refund time from 3 days to 4 hours.")
bullet("Moved reconciliation jobs from cron scripts to Kafka consumers, reducing mismatches by 70%.")
bullet("Led migration of 14 services from EC2 to Kubernetes (EKS) with zero downtime.")
bullet("Mentored 2 junior engineers; ran the team's on-call rotation.")
para("Software Engineer - CartNest, Bengaluru (Jun 2022 - Jun 2023)", bold=True)
bullet("Wrote order-tracking APIs in Python/FastAPI serving 3k requests/second at p99 < 120 ms.")
bullet("Added Redis caching to catalog reads, lowering PostgreSQL load by 45%.")
bullet("Built CI pipelines with GitHub Actions, cutting deploy time from 25 to 8 minutes.")
heading("Skills")
para("Go, Python, PostgreSQL, Redis, Kafka, Docker, Kubernetes, AWS (EKS, SQS, RDS), gRPC, REST, GitHub Actions, Prometheus/Grafana", space_after=6)
heading("Projects")
bullet("ratelimitd - open-source distributed rate limiter in Go (300+ GitHub stars).")
heading("Education")
para("B.Tech, Computer Science - RV College of Engineering, Bengaluru (2018 - 2022), CGPA 8.4")

OUT.parent.mkdir(parents=True, exist_ok=True)
doc.save(OUT)
print("wrote", OUT)
