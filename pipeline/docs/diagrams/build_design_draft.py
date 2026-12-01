"""Render the CI/CD design as one PNG — the UAT/PROD split, DRAFT.

    python docs/diagrams/build_design_draft.py

Writes, next to this script:

    diagram-design-draft.html        the source (this is what you edit)
    Pipeline-uat-prod-draft.png       the slide

WHAT CHANGES AGAINST Pipeline-Design-UAT-PROD-customer.png

  * The data tier is split. UAT and PROD no longer share one PostgreSQL
    server: each environment gets its own server, its own database and its
    own role, so the two are separated by geography and not only by grants.

  * Every host now says what actually runs on it, in podman terms. The CI
    host carries jenkins, registry and the UAT app container; the PROD host
    carries the app container and nothing else.

The addresses are the generic ones (192.168.10.x), the databases are
appdb_uat / appdb_prod and the roles app_uat / app_prod, so this copy
carries no real host, repository or credential.

    python docs/diagrams/build_design_draft.py          # render everything
    python docs/diagrams/build_design_draft.py --html   # HTML only
"""

from __future__ import annotations

import sys
from pathlib import Path
from string import Template

sys.path.insert(0, str(Path(__file__).resolve().parent / "pipeline"))

from build_diagrams import render  # noqa: E402

HERE = Path(__file__).resolve().parent

PALETTE = dict(
    ink="#1A1A1A",
    grey="#555555",
    line="#C9C9C9",
    blue="#0B3D91",
    blueband="#DEE8F7",
    blueedge="#9DB8DC",
    red="#B30000",
    redband="#FBE3E3",
    rededge="#E39A9A",
    green="#1B6B3A",
    greenbg="#E9F5EE",
    amber="#8A4A00",
    redbg="#FBECEC",
    infobg="#EAF1F8",
    yellow="#FFF3CD",
    yellowedge="#C9A227",
    yellowink="#7A5A00",
    gitlab="#FC6D26",
    postgres="#336791",
)

CSS = Template("""
  :root {
    --ink: $ink; --grey: $grey; --line: $line;
    --blue: $blue; --blueband: $blueband; --blueedge: $blueedge;
    --red: $red; --redband: $redband; --rededge: $rededge;
    --green: $green; --amber: $amber;
    --greenbg: $greenbg; --redbg: $redbg; --infobg: $infobg;
    --yellow: $yellow; --yellowedge: $yellowedge; --yellowink: $yellowink;
    --gitlab: $gitlab; --postgres: $postgres;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0; background: #FFFFFF; color: var(--ink);
    font-family: "Segoe UI", "Helvetica Neue", Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  .sheet { padding: 24px 24px 18px; width: 1620px; }
  .rule { height: 5px; background: var(--blue); border-radius: 3px; margin: 0 0 16px 0; }

  /* ================= the canvas ================= */
  .canvas { position: relative; display: flex; gap: 56px; align-items: stretch; }
  .leftcol {
    position: relative; flex: 0 0 176px; display: flex; flex-direction: column;
  }
  .rightcol { flex: 1 1 auto; display: flex; flex-direction: column; gap: 26px; }
  /* the dashed run that comes down from the hook and ends at the SCM box.
     It is drawn behind the white GitLab card, so it stops at the card. */
  .leftcol::after { content: ""; position: absolute; left: 17px; top: 104px; bottom: 0;
                    border-left: 1.4px dashed #8A8A8A; z-index: 1; }

  /* ---- the numbered callout circles ---- */
  .callout {
    position: absolute; width: 29px; height: 29px; border-radius: 50%;
    background: var(--yellow); border: 1.5px solid var(--yellowedge);
    color: var(--yellowink); font-size: 14px; font-weight: 700;
    display: flex; align-items: center; justify-content: center;
    box-shadow: 0 1px 3px rgba(0,0,0,.14); z-index: 9;
  }
  .callout.plain { position: static; box-shadow: none; }
  /* a callout that sits inside a card, in the card's own header row */
  .callout.inline { position: static; width: 20px; height: 20px; font-size: 11px;
                     box-shadow: none; flex: 0 0 20px; margin-right: 6px; }

  /* ================= the SCM box, far left ================= */
  .legend2 { position: relative; z-index: 2; padding: 1px 0 0 26px; margin-top: 40px; }
  .legend2 .txt { font-size: 11px; color: var(--ink); line-height: 1.45; }
  .legend2 .txt b { display: block; font-size: 11.5px; }

  /* ---- the dashed path: up out of the GitLab server, into the CD band ---- */
  .hookh { position: absolute; right: 100%; top: 24px; width: 273px;
           border-top: 1.4px dashed #8A8A8A; }
  .hookh::after {
    content: ""; position: absolute; right: -1px; top: -4.5px;
    border-left: 8px solid #8A8A8A; border-top: 4.5px solid transparent;
    border-bottom: 4.5px solid transparent;
  }

  .gitbox {
    position: relative; z-index: 2; margin-top: auto; background: #FFFFFF;
    border: 1px solid var(--line); border-radius: 10px; padding: 9px 11px 10px 11px;
    box-shadow: 0 1px 3px rgba(0,0,0,.07);
  }
  .gitbox .wordmark {
    display: flex; align-items: center; gap: 6px; font-size: 13px; font-weight: 700;
    color: var(--ink);
  }
  .gitbox .wordmark i {
    font-style: normal; background: var(--gitlab); color: #FFFFFF; border-radius: 4px;
    font-size: 10px; padding: 2px 6px; letter-spacing: .5px;
  }
  .gitbox .sub { font-size: 10.5px; color: var(--ink); margin: 4px 0 0 0; line-height: 1.35; }

  /* ---- the arrow from the SCM into the CI band ---- */
  .conn { position: absolute; left: 100%; top: 50%; width: 56px; height: 20px;
          transform: translateY(-50%); }
  .conn .line { position: absolute; left: 0; right: 7px; top: 9px;
                border-top: 1.6px solid var(--ink); }
  .conn .line::after {
    content: ""; position: absolute; right: -1px; top: -4.5px;
    border-left: 8px solid var(--ink); border-top: 4.5px solid transparent;
    border-bottom: 4.5px solid transparent;
  }
  .conn .num {
    position: absolute; left: 13px; top: -21px; width: 29px; height: 29px;
    border-radius: 50%; background: var(--yellow); border: 1.5px solid var(--yellowedge);
    color: var(--yellowink); font-size: 14px; font-weight: 700;
    display: flex; align-items: center; justify-content: center;
  }

  /* ================= the bands ================= */
  .band { position: relative; border: 1.5px solid; border-radius: 3px; }
  .band.cd { background: var(--redband); border-color: var(--rededge); }
  .band.ci { background: var(--blueband); border-color: var(--blueedge);
             align-self: flex-start; width: 620px; }
  .band-h {
    display: flex; align-items: center; justify-content: space-between;
    font-size: 12.5px; font-weight: 700; letter-spacing: .8px; padding: 7px 12px 0 12px;
  }
  .band.cd .band-h { color: var(--red); }
  .band.ci .band-h { color: var(--blue); }
  .band-title { display: flex; align-items: center; gap: 9px; }
  .hostpill { font-size: 10px; font-weight: 700; letter-spacing: .1px;
              font-family: Consolas, "DejaVu Sans Mono", monospace;
              color: inherit; background: #FFFFFF; border: 1px solid currentColor;
              border-radius: 4px; padding: 2px 7px; }
  .brands { display: flex; gap: 8px; }
  .brand { font-size: 11px; font-weight: 800; letter-spacing: .6px; color: #FFFFFF;
           border-radius: 4px; padding: 3px 9px; }
  .brand.podman { background: var(--blue); }
  .brand.trivy { background: #5A3E8B; }
  .brand.glab { background: transparent; color: var(--gitlab); padding: 3px 0; }
  .band-b { padding: 8px 12px 12px 12px; }
  .band-note { font-size: 9.5px; color: var(--grey); margin-top: 8px; line-height: 1.35; }

  /* ================= the environments ================= */
  .env-row { position: relative; display: flex; gap: 10px; align-items: stretch;
             padding-top: 50px; }
  /* one column per environment: the environment box, and under it the two
     things that belong to it — the containers on its host, and its database */
  .site { display: flex; flex-direction: column; }
  .site.uat { flex: 1 1 300px; margin-left: 44px; }
  .site.prod { flex: 1 1 300px; }

  .env { position: relative; background: #FFFFFF; border: 1.5px dashed #8A8A8A;
         border-radius: 4px; padding: 30px 10px 10px 10px;
         display: flex; flex-direction: column; }
  .env-t { position: absolute; left: 10px; top: 8px; font-size: 11.5px; font-weight: 700; }
  .env-host { display: inline-block; font-size: 9.5px; font-weight: 700; letter-spacing: .1px;
              font-family: Consolas, "DejaVu Sans Mono", monospace; color: #FFFFFF;
              background: var(--blue); border-radius: 4px; padding: 1px 7px; margin-left: 8px; }

  .env-chips { display: flex; gap: 8px; align-items: stretch; flex: 1 1 auto; }
  .echip { flex: 1 1 0; background: #FFFFFF; border: 1px solid var(--line);
           border-radius: 10px; padding: 14px 7px; text-align: center;
           font-size: 11px; font-weight: 600; color: var(--ink);
           box-shadow: 0 1px 2px rgba(0,0,0,.05);
           display: flex; align-items: center; justify-content: center; }
  .earrow { flex: 0 0 13px; display: flex; align-items: center; justify-content: center;
            font-size: 13px; color: var(--ink); }

  /* ---- the two cards under an environment ---- */
  .site-lower { margin-top: 15px; display: flex; gap: 12px; align-items: stretch; }
  /* the dashed stub that ties each card back to the environment above it */
  .stub::before { content: ""; position: absolute; left: 50%; bottom: 100%;
                   height: 15px; border-left: 1.4px dashed #8A8A8A; }

  /* ---- what podman actually runs on the host ---- */
  .containers { position: relative; flex: 1 1 auto; min-height: 112px;
                background: #FFFFFF; border: 1px solid var(--line);
                border-radius: 10px; padding: 8px 10px 9px 10px;
                box-shadow: 0 1px 3px rgba(0,0,0,.06); }
  .card-h { display: flex; align-items: center;
            font-size: 9.5px; font-weight: 800; letter-spacing: .7px; color: var(--ink); }
  .chost { font-family: Consolas, "DejaVu Sans Mono", monospace; font-size: 9.5px;
           color: var(--grey); margin: 2px 0 6px 0; }
  .crow { display: flex; align-items: baseline; gap: 6px; font-size: 10px;
          border-top: 1px solid #EFEFEF; padding: 3px 0; line-height: 1.3; }
  .crow .cname { font-family: Consolas, "DejaVu Sans Mono", monospace;
                 font-weight: 700; color: var(--ink); flex: 0 0 auto; }
  .crow .cdesc { color: var(--grey); flex: 1 1 auto; }
  .crow .cport { font-family: Consolas, "DejaVu Sans Mono", monospace;
                 font-weight: 700; color: var(--blue); flex: 0 0 auto; }
  .cnote { font-size: 9px; color: var(--grey); margin-top: 6px; line-height: 1.35; }

  /* ---- the data tier: one server per environment ---- */
  .dbcard { position: relative; flex: 0 0 158px; background: #FFFFFF;
            border: 1.5px solid var(--postgres); border-radius: 10px;
            padding: 8px 11px 9px 11px; box-shadow: 0 1px 3px rgba(0,0,0,.07); }
  .db-head { display: flex; align-items: center; gap: 4px; }
  .db-head .wordmark { font-size: 11.5px; font-weight: 800; color: var(--postgres); }
  .db-head .wordmark i { font-style: normal; background: var(--postgres); color: #FFFFFF;
                         border-radius: 4px; font-size: 9px; padding: 2px 6px;
                         letter-spacing: .5px; margin-right: 6px; }
  .dbhost { font-family: Consolas, "DejaVu Sans Mono", monospace; font-size: 10.5px;
            font-weight: 700; color: var(--ink); margin-top: 5px; }
  .dbname { font-family: Consolas, "DejaVu Sans Mono", monospace; font-size: 10.5px;
            font-weight: 700; color: var(--postgres); margin-top: 4px; }
  .dbsub { font-size: 9px; color: var(--grey); margin-top: 3px; line-height: 1.35; }

  /* ---- the manual approval task ---- */
  .approval { position: relative; flex: 0 0 186px; align-self: flex-start; margin-top: 44px;
              background: #FFFFFF; border: 1px solid var(--line); border-radius: 12px;
              padding: 10px 12px 12px 12px; box-shadow: 0 1px 3px rgba(0,0,0,.07); }
  .approval-h { font-size: 11.5px; font-weight: 700; color: var(--ink); text-align: center;
                border-bottom: 1px solid var(--line); padding-bottom: 6px; }
  .approval p { font-size: 10.5px; color: var(--grey); margin: 9px 0 10px 0;
                line-height: 1.4; text-align: center; }
  .dotted { border-top: 1px dotted #AAAAAA; margin-bottom: 10px; }
  .btn { display: block; text-align: center; font-size: 12.5px; font-weight: 700;
         color: #FFFFFF; border-radius: 6px; padding: 8px 0; margin-bottom: 8px; }
  .btn.reject { background: #D40000; }
  .btn.ok { background: #4CAF50; }

  /* ---- the green arrow from the approval to production ---- */
  .greenarrow { flex: 0 0 34px; align-self: flex-start; margin-top: 82px;
                display: flex; align-items: center; justify-content: center; }
  .greenarrow .line { flex: 1 1 auto; border-top: 2px dashed #3DA35D; position: relative; }
  .greenarrow .line::after { content: ""; position: absolute; right: -1px; top: -5px;
                              border-left: 8px solid #3DA35D; border-top: 5px solid transparent;
                              border-bottom: 5px solid transparent; }

  /* ================= the CI band ================= */
  .ci-chips { display: flex; gap: 10px; align-items: stretch; }
  .cchip { flex: 1 1 0; background: #FFFFFF; border: 1px solid #B9C7DC; border-radius: 12px;
           padding: 11px 6px; text-align: center; box-shadow: 0 1px 2px rgba(0,0,0,.05); }
  .cchip .wordmark { display: inline-block; font-size: 10.5px; font-weight: 800;
                     letter-spacing: .5px; color: #FFFFFF; border-radius: 5px;
                     padding: 3px 8px; margin-bottom: 8px; }
  .cchip .t { font-size: 11px; font-weight: 600; color: var(--ink); }
  .cchip.gate { border-color: var(--green); }
  .cchip.gate .t { color: var(--green); }
  .carrow { flex: 0 0 14px; display: flex; align-items: center; justify-content: center;
            font-size: 13px; color: var(--ink); }

  /* ================= the legend, one thin line under the canvas ================= */
  .legend { display: flex; flex-wrap: wrap; gap: 3px 18px; margin-top: 12px;
            font-size: 10px; color: var(--grey); }
  .legend span { display: flex; align-items: center; gap: 5px; }
  .legend i { width: 16px; height: 16px; border-radius: 50%; background: var(--yellow);
              border: 1px solid var(--yellowedge); color: var(--yellowink); font-style: normal;
              font-size: 9px; font-weight: 700; display: inline-flex; align-items: center;
              justify-content: center; flex: 0 0 16px; }
""")


# --------------------------------------------------------------------------- #
#  The content — generic on purpose. No real host, repository or credential.
# --------------------------------------------------------------------------- #
HOST_CI = "192.168.10.104"       # UAT + CI
HOST_PROD = "192.168.10.105"     # PROD
HOST_DB_UAT = "192.168.10.103"   # the UAT database, on its own server
HOST_DB_PROD = "192.168.10.106"  # the PROD database, on its own server

LEGEND = [
    (1, "GitLab &rarr; Jenkins"),
    (2, "the trigger starts the run"),
    (3, "the data tier &mdash; one server, one database and one role each"),
    (4, "the approval gate &mdash; in the PROD job"),
    (5, "one private repo, pinned"),
    (6, "PROD live"),
    (7, "what podman runs on each host"),
]

# (wordmark, class, title, is a gate)
CI_CHIPS = [
    ("TRIVY", "trivy", "Code Scan", True),
    ("PODMAN", "podman", "Build Image", False),
    ("PODMAN", "podman", "Push to Registry", False),
    ("TRIVY", "trivy", "Image Scan", True),
]

ENV_CHIPS = {
    "uat": ["Pull Image", "Deploy", "Deploy Database &amp; Application"],
    "prod": ["Pull Image", "Deploy", "Deploy Database &amp; Application"],
}

# (container, what it is, port) — the long-running ones only
UAT_CONTAINERS = [
    ("jenkins", "the CI controller", ":8081"),
    ("registry", "holds the built image", ":8082"),
    ("intranet-uat", "the intranet app", ":8097"),
]
UAT_CONTAINER_NOTE = ("build-only, removed after every build: "
                      "trivy &middot; bun audit &middot; the verify container")

PROD_CONTAINERS = [
    ("intranet", "the intranet app", ":8093"),
]
PROD_CONTAINER_NOTE = ("nothing else on this host &mdash; no CI, "
                       "no registry, no scanner")

# the data tier, split: one server per environment
UAT_DB = dict(host=HOST_DB_UAT, name="appdb_uat", role="app_uat",
              sub="only UAT reaches this server")
PROD_DB = dict(host=HOST_DB_PROD, name="appdb_prod", role="app_prod",
               sub="only PROD reaches this server")

# the dashed elbow that comes in from the far left and points at the box
HOOKIN = '<div class="hookh"></div>'


def env_box(kind: str, title: str, num: int = 0, extra: str = "",
            num_style: str = "left:-16px; top:-16px;", host: str = "") -> str:
    chips = "".join(
        (f'<div class="echip">{t}</div>'
         + ('<div class="earrow">&rarr;</div>' if i < len(ENV_CHIPS[kind]) - 1 else ""))
        for i, t in enumerate(ENV_CHIPS[kind]))
    callout = (f'<div class="callout" style="{num_style}">{num}</div>' if num else "")
    hostpill = f'<span class="env-host">{host}</span>' if host else ""
    return (f'<div class="env {kind}">{callout}{extra}'
            f'<div class="env-t">{title}{hostpill}</div>'
            f'<div class="env-chips">{chips}</div></div>')


def containers_panel(host: str, rows: list, note: str, num: int = 0) -> str:
    body = "".join(
        f'<div class="crow"><span class="cname">{name}</span>'
        f'<span class="cdesc">{desc}</span>'
        f'<span class="cport">{port}</span></div>'
        for name, desc, port in rows)
    callout = (f'<span class="callout inline">{num}</span>' if num else "")
    return (f'<div class="containers stub">'
            f'<div class="card-h">{callout}PODMAN CONTAINERS</div>'
            f'<div class="chost">on {host}</div>{body}'
            f'<div class="cnote">{note}</div></div>')


def db_panel(db: dict, num: int = 0) -> str:
    callout = (f'<span class="callout inline">{num}</span>' if num else "")
    return (f'<div class="dbcard stub">'
            f'<div class="db-head">{callout}'
            f'<span class="wordmark"><i>PSQL</i>PostgreSQL</span></div>'
            f'<div class="dbhost">{db["host"]}</div>'
            f'<div class="dbname">{db["name"]}</div>'
            f'<div class="dbsub">role {db["role"]}<br>{db["sub"]}</div>'
            f'</div>')


def build_html() -> str:
    ci_chips = "".join(
        (f'<div class="cchip{" gate" if gate else ""}">'
         f'<div><span class="wordmark brand {cls}">{wm}</span></div>'
         f'<div class="t">{t}</div>'
         + '</div>'
         + ('<div class="carrow">&rarr;</div>' if i < len(CI_CHIPS) - 1 else ""))
        for i, (wm, cls, t, gate) in enumerate(CI_CHIPS))

    legend = "".join(f'<span><i>{n}</i>{t}</span>' for n, t in LEGEND)

    uat_site = (
        '<div class="site uat">'
        + env_box("uat", "UAT Environment", 0, HOOKIN,
                  host=f"{HOST_CI} &middot; with CI")
        + '<div class="site-lower">'
        + db_panel(UAT_DB, 3)
        + containers_panel(HOST_CI, UAT_CONTAINERS, UAT_CONTAINER_NOTE, 7)
        + '</div></div>'
    )

    prod_site = (
        '<div class="site prod">'
        + env_box("prod", "Production Environment", 6,
                  num_style="right:-15px; top:-15px;",
                  host=HOST_PROD)
        + '<div class="site-lower">'
        + containers_panel(HOST_PROD, PROD_CONTAINERS, PROD_CONTAINER_NOTE)
        + db_panel(PROD_DB, 3)
        + '</div></div>'
    )

    body = f"""
  <div class="canvas">

    <!-- ================= LEFT: the SCM ================= -->
    <div class="leftcol">
      <div class="legend2">
        <div class="callout plain" style="margin-left:-40px;">2</div>
        <div class="txt">
          <b>GitLab and Jenkins</b>
          connection
        </div>
      </div>

      <div class="gitbox">
        <div class="callout" style="left:-16px; top:-16px;">5</div>
        <div class="wordmark"><i>GL</i> GitLab</div>
        <div class="sub">Private GitLab Repo</div>
        <div class="conn">
          <div class="num">1</div>
          <div class="line"></div>
        </div>
      </div>
    </div>

    <!-- ================= RIGHT: CD over CI ================= -->
    <div class="rightcol">

      <!-- ---------- CD ---------- -->
      <div class="band cd">
        <div class="band-h">
          <span class="brands">
            <span class="brand podman">PODMAN</span>
          </span>
          <span class="band-title">CD (Continuous Deployment)
            <span class="hostpill">{HOST_CI} (UAT) &rarr; {HOST_PROD} (PROD)</span>
          </span>
        </div>
        <div class="band-b">
          <div class="env-row">

            {uat_site}

            <div class="approval">
              <div class="callout" style="left:-16px; top:-16px;">4</div>
              <div class="approval-h">Manual Approval Task</div>
              <p>Promote the same image to production?</p>
              <div class="dotted"></div>
              <div class="btn reject">Reject</div>
              <div class="btn ok">Approval</div>
            </div>

            <div class="greenarrow"><div class="line"></div></div>

            {prod_site}

          </div>

        </div>
      </div>

      <!-- ---------- CI ---------- -->
      <div class="band ci">
        <div class="band-h">
          <span class="brands"><span class="brand glab">GITLAB</span></span>
          <span class="band-title">CI (Continuous Integration)
            <span class="hostpill">{HOST_CI}</span>
          </span>
        </div>
        <div class="band-b">
          <div class="ci-chips">{ci_chips}</div>
        </div>
      </div>

    </div>
  </div>

  <div class="legend">{legend}</div>
"""

    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Pipeline design — UAT/PROD draft</title>
<style>{CSS.substitute(**PALETTE)}</style></head>
<body><div class="sheet">
  <div class="rule"></div>
  {body}
</div></body></html>
"""


def main() -> int:
    html_path = HERE / "diagram-design-draft.html"
    png_path = HERE / "Pipeline-uat-prod-draft.png"

    html_path.write_text(build_html(), encoding="utf-8")
    print(f"wrote {html_path}")

    if "--html" in sys.argv:
        return 0

    render(html_path, png_path, 1670, 1000)
    return 0


if __name__ == "__main__":
    sys.exit(main())
