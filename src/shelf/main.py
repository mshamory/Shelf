from __future__ import annotations

import html as html_lib
import logging
import re
import shutil
from contextlib import asynccontextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from sqlalchemy import func, or_
from sqlmodel import Session, col, select
from starlette.concurrency import run_in_threadpool

from . import __version__, auth, dictionary, opds, origins, translate
from .capture import (
    CaptureError,
    add_chapter,
    chapters_at,
    compare_page,
    create_novel,
    identify_novel,
    match_score,
    novel_by_nu_url,
)
from .config import settings
from .db import (
    BROWSER_PREFIX,
    Chapter,
    ChapterVersion,
    GlossaryTerm,
    Novel,
    Translation,
    TrimRule,
    get_session,
    has_archive,
    init_db,
    restore_version,
    save_version,
    utcnow,
)
from .extract import SIDE_SEASON, sanitize, text_length
from .gaps import find_season_gaps, gaps_before, missing_count, reason_counts
from .glossary import InvalidTerm, compile_term, compile_terms, mark_terms, mentions, split_aliases
from .images import (
    STORED_NAME_RE,
    editable_images,
    fetch_status,
    images_dir,
    read_archived_image,
    resolve_images,
    restore_image_sources,
    save_image,
    start_image_fetch,
    wanted_images,
)
from .library import (
    ARCHIVE_SUFFIXES,
    CannotCombine,
    _url_key,
    apply_metadata,
    combine,
    delete_captures,
    delete_versions,
    import_wacz,
    library_rel,
    resequence,
    scan_status,
    start_scan,
)
from .novelupdates import MetadataError, fetch_series, is_series_url, parse_series_page
from .reading import (
    STATUSES,
    chapters_left,
    keep_new,
    new_chapters,
    new_count,
    note_read,
    read_time,
)
from .saved import MAX_PAGE_BYTES, add_saved_pages, is_saved_page
from .trim import MODES, InvalidRule, apply_rules, compile_rule, compile_rules
from .version import build_info
from .volumes import UPLOADS_DIR, volume_number

log = logging.getLogger("shelf")
HERE = Path(__file__).parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.library_dir.mkdir(parents=True, exist_ok=True)
    settings.covers_dir.mkdir(parents=True, exist_ok=True)
    init_db()
    translate.check_settings()
    if settings.scan_on_startup:
        start_scan()
    yield


app = FastAPI(title="Shelf", version=build_info()["version"], lifespan=lifespan)
# Sign-in, when a password or login proxy is set up. Inside CORS, so a 401 still tells the
# extension what went wrong.
app.add_middleware(auth.AuthMiddleware)
# The browser extension calls the API from its own origin.
app.add_middleware(CORSMiddleware, allow_origin_regex=origins.EXTENSION_ORIGIN,
                   allow_methods=["GET", "POST"], allow_headers=["Content-Type", "Authorization"])
# Outermost: refuses what other websites send, when SHELF_ALLOWED_HOSTS is set.
app.add_middleware(origins.OriginMiddleware)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")
templates.env.globals.update(version=build_info()["version"], commit=build_info()["commit"],
                             settings=settings, has_archive=has_archive)


def asset(path: str) -> str:
    """A static file's address, changing whenever the file does, so browsers never pair a
    cached old script or style with a newer page."""
    try:
        stamp = format((HERE / "static" / path).stat().st_mtime_ns, "x")
    except OSError:
        stamp = __version__
    return f"/static/{path}?v={stamp}"


templates.env.globals["asset"] = asset
templates.env.globals["translator"] = lambda: (s.name if (s := translate.service()) else None)
templates.env.filters["read_time"] = read_time


def epub_file(novel: Novel, url: str) -> str:
    """The e-book a chapter is from: the novel's file, or the volume in its folder."""
    if novel.wacz_path.endswith("/"):
        name = url.removeprefix("epub:").split("/", 1)[0]
        return novel.wacz_path + name
    return novel.wacz_path


templates.env.globals["epub_file"] = epub_file


def signed_addon(kind: str) -> bool:
    from . import extensions

    return extensions.signed(kind) is not None


templates.env.globals["signed_addon"] = signed_addon

SessionDep = Annotated[Session, Depends(get_session)]


def flash_redirect(url: str, msg: str | None = None, error: bool = False) -> RedirectResponse:
    from urllib.parse import quote

    if msg:
        url, hash_, fragment = url.partition("#")
        url += ("&" if "?" in url else "?") + ("error=" if error else "msg=") + quote(msg)
        url += hash_ + fragment  # the query must come before any #fragment
    return RedirectResponse(url, status_code=303)


def get_novel(session: Session, novel_id: int) -> Novel:
    novel = session.get(Novel, novel_id)
    if novel is None:
        raise HTTPException(404, "Novel not found")
    return novel


def visible_chapters(session: Session, novel_id: int, include_hidden: bool = False):
    q = select(Chapter.id, Chapter.position, Chapter.number, Chapter.number_end,
               Chapter.auto_number_end, Chapter.season,
               Chapter.season_label, Chapter.title, Chapter.char_count, Chapter.word_count,
               Chapter.hidden,
               Chapter.url, Chapter.auto_title, Chapter.auto_number, Chapter.custom_title,
               Chapter.custom_number, Chapter.custom_season,
               Chapter.origin, Chapter.duplicate).where(Chapter.novel_id == novel_id)
    if not include_hidden:
        q = q.where(Chapter.hidden == False)  # noqa: E712
    # Rows without the ORM's bookkeeping: a novel can have thousands of chapters.
    return session.connection().execute(q.order_by(Chapter.position)).all()


def novel_gaps(session: Session, novel_id: int | None = None,
               novel_ids: list[int] | None = None):
    """Missing-chapter gaps per novel (one, some or all). Hidden chapters don't count: a
    chapter hidden as the wrong page or a bad copy leaves its number missing."""
    q = select(Chapter.novel_id, Chapter.season, Chapter.season_label, Chapter.number,
               Chapter.number_end).where(Chapter.hidden == False)  # noqa: E712
    nq = select(Novel.id, Novel.unreadable_chapters)
    if novel_id is not None:
        novel_ids = [novel_id]
    if novel_ids is not None:
        q = q.where(col(Chapter.novel_id).in_(novel_ids))
        nq = nq.where(col(Novel.id).in_(novel_ids))
    rows: dict[int, list] = {}
    # Plain tuples: every chapter of the library can pass through here.
    for nid, season, label, number, end in session.connection().execute(q).all():
        rows.setdefault(nid, []).append((season, label, number, end))
    unreadable = {nid: {int(k): v for k, v in (u or {}).items()}
                  for nid, u in session.exec(nq).all()}
    return {nid: find_season_gaps(r, unreadable.get(nid)) for nid, r in rows.items()}


# Missing chapters per novel for the library, with a summary of the shown chapters'
# numbers they were worked out from: {novel id: (summary, count)}.
_missing_cache: dict[int, tuple[tuple, int]] = {}


def missing_counts(session: Session) -> dict[int, int]:
    """Missing chapters per novel. Working out the gaps of every novel means reading every
    chapter of the library, so it's done again only for novels whose shown chapters'
    numbers, sections or unreadable chapters changed (summed up in SQL, from an index)."""
    num = func.coalesce(Chapter.number, -1.0)
    season = func.coalesce(Chapter.season, -1)
    summaries = {nid: tuple(rest) for nid, *rest in session.connection().execute(
        select(Chapter.novel_id, func.count(), func.min(num), func.max(num), func.total(num),
               func.total(num * num), func.total(num * num * num), func.total(Chapter.number_end), func.total(season * (num + 2)),
               func.total(func.length(Chapter.season_label) * (season + 2)))
        .where(Chapter.hidden == False)  # noqa: E712
        .group_by(Chapter.novel_id)).all()}
    for nid, unreadable in session.exec(select(Novel.id, Novel.unreadable_chapters)).all():
        if nid in summaries:
            summaries[nid] += (tuple(sorted((unreadable or {}).items())),)
    stale = [nid for nid, key in summaries.items()
             if _missing_cache.get(nid, (None,))[0] != key]
    if stale:
        gaps = novel_gaps(session, novel_ids=stale)
        for nid in stale:
            _missing_cache[nid] = (summaries[nid], missing_count(gaps.get(nid, [])))
    return {nid: _missing_cache[nid][1] for nid in summaries if _missing_cache[nid][1]}


# -- library ---------------------------------------------------------------


def matches(novel: Novel, q: str) -> bool:
    """The library's text filter: title, other names, authors, genres or tags."""
    return q.lower() in " ".join([novel.title, novel.archive_title, *novel.alt_names,
                                  *novel.authors, *novel.genres, *novel.tags]).lower()


def shown_counts(session: Session) -> dict[int, int]:
    """Shown chapters per novel."""
    return dict(
        session.exec(
            select(Chapter.novel_id, func.count(Chapter.id))
            .where(Chapter.hidden == False)  # noqa: E712
            .group_by(Chapter.novel_id)
        ).all()
    )


@app.get("/", response_class=HTMLResponse)
def library(request: Request, session: SessionDep, q: str = "", sort: str = "recent",
            status: str = ""):
    counts = shown_counts(session)
    missing = missing_counts(session)
    novels = list(session.exec(select(Novel)).all())
    if q:
        novels = [n for n in novels if matches(n, q)]
    left = chapters_left(session)
    new = {n.id: k for n in novels if (k := new_count(n, left.get(n.id, 0)))}
    # How many novels each filter shows (within the text filter), for the filter links.
    status_counts = {key: sum(1 for n in novels if n.reading_status == key) for key in STATUSES}
    status_counts["new"] = len(new)
    if status == "new":
        novels = [n for n in novels if n.id in new]
    elif status in STATUSES:
        novels = [n for n in novels if n.reading_status == status]
    else:
        status = ""
    if sort == "title":
        novels.sort(key=lambda n: n.title.lower())
    elif sort == "added":
        novels.sort(key=lambda n: n.added_at, reverse=True)
    elif sort == "updated":
        novels.sort(key=lambda n: n.updated_at or n.added_at, reverse=True)
    else:
        novels.sort(key=lambda n: (n.last_read_at or n.added_at), reverse=True)

    # Your place in each novel: its id and title (not the chapter's text).
    places = {row.id: row for row in session.exec(
        select(Chapter.id, Chapter.title).where(col(Chapter.id).in_(
            [n.last_chapter_id for n in novels if n.last_chapter_id]))).all()}
    progress = {n.id: places[n.last_chapter_id] for n in novels
                if n.last_chapter_id in places}
    # Continue reading: the novels read last that have chapters left, on the unfiltered
    # library. Finished and dropped novels aren't offered.
    resume = [] if q or status else sorted(
        (n for n in novels if n.id in progress and left.get(n.id) and n.last_read_at
         and n.reading_status not in ("finished", "dropped")),
        key=lambda n: n.last_read_at, reverse=True)[:3]
    return templates.TemplateResponse(
        request,
        "library.html",
        {"novels": novels, "counts": counts, "progress": progress, "q": q, "sort": sort,
         "resume": resume,
         "scan": scan_status, "missing": missing, "status": status,
         "statuses": STATUSES, "status_counts": status_counts, "new": new, "left": left,
         "all_novels": sorted(session.exec(select(Novel)).all(), key=lambda n: n.title.lower())},
    )


@app.post("/scan")
def scan(force: Annotated[bool, Form()] = False):
    started = start_scan(force=force)
    return flash_redirect("/", "Scanning library…" if started else "A scan is already running")


@app.get("/api/scan")
def scan_state():
    return asdict(scan_status)


SAFE_NAME_RE = re.compile(r"[^\w.\- ()\[\]]+")


@app.post("/upload")
async def upload(session: SessionDep, files: list[UploadFile],
                 novel: Annotated[str, Form()] = "new", title: Annotated[str, Form()] = "",
                 volumes: Annotated[bool, Form()] = False):
    """WACZ archives and e-books (each one a novel) and saved pages (chapters for `novel`,
    or for a new novel), in one upload. E-books become volumes of `novel` when it is a
    folder of volumes or was captured from the browser (its e-books' chapters then replace
    the captured ones), or, with `volumes`, of one new novel."""
    archives = [f for f in files if (f.filename or "").lower().endswith(ARCHIVE_SUFFIXES)]
    pages = [f for f in files if is_saved_page(f.filename or "")]
    others = [f.filename for f in files if f not in archives and f not in pages]
    if not archives and not pages:
        return flash_redirect(
            "/", "Upload .wacz archives, .epub e-books or saved web pages (.html, .mhtml)",
            error=True)
    if archives and not settings.allow_uploads:
        return flash_redirect("/", "Uploading archives is disabled", error=True)
    target = None
    if novel != "new":
        try:
            target = get_novel(session, int(novel))
        except (ValueError, HTTPException):
            return flash_redirect("/", "Unknown novel", error=True)

    messages, errors, touched = [], [], []
    books = [f for f in archives if (f.filename or "").lower().endswith(".epub")]
    folder, captured = None, None
    if books and target is not None and has_archive(target) and target.wacz_path.endswith("/"):
        folder = settings.library_dir / target.wacz_path
    elif books and target is not None and not has_archive(target):
        # A novel captured from the browser: the e-books become its folder of volumes.
        folder = _free_folder(settings.library_dir / UPLOADS_DIR
                              / _volumes_folder_name(books, target.title))
        captured = sum(c.origin == "browser" for c in target.chapters)
    elif books and target is not None:
        archives = [f for f in archives if f not in books]
        errors.append(f"“{target.title}” is imported from {target.wacz_path}, so e-books can't "
                      f"be added to it as volumes; not uploaded: "
                      + ", ".join(f.filename or "" for f in books))
    elif books and volumes:
        folder = settings.library_dir / UPLOADS_DIR / _volumes_folder_name(books, title)
    if folder is not None:
        archives = [f for f in archives if f not in books]
        for f in books:
            await _save_upload(folder, f)
        if captured is not None:
            target.wacz_path = library_rel(folder)
            session.commit()
        imported = await run_in_threadpool(import_wacz, session, folder, captured is not None,
                                           captured is not None)
        touched.append(imported.id)
        if imported.import_error:
            errors.append(imported.import_error)
        else:
            n = len(books)
            messages.append(f"Added {n} volume{'s' if n != 1 else ''} to “{imported.title}”; "
                            f"{len(imported.chapters)} chapters in all")
            if captured:
                messages.append(_replaced_note(
                    captured - sum(c.origin == "browser" for c in imported.chapters)))
            if imported.import_warning:
                errors.append(imported.import_warning)
    for f in archives:
        imported = await _import_uploaded_archive(session, f)
        touched.append(imported.id)
        if imported.import_error:
            errors.append(f"{f.filename}: {imported.import_error}")
        else:
            messages.append(f"Imported {len(imported.chapters)} chapters from {f.filename}")
    if pages:
        report = await _add_uploaded_pages(session, target, pages, title)
        if report.novel is not None:
            touched.append(report.novel.id)
        (messages if report.novel is not None else errors).append(report.summary())
    if others:
        errors.append("Not an archive, e-book or saved page: " + ", ".join(others))
    dest = f"/novel/{touched[0]}" if len(set(touched)) == 1 else "/"
    msg = ". ".join(messages + errors)
    return flash_redirect(dest, msg, error=not messages)


def _volumes_folder_name(books: list[UploadFile], title: str) -> str:
    """The folder new volumes go in: the title given, else the series their file names
    share ("Ishura - Volume 10.epub" -> "Ishura")."""
    names = [n for f in books if (n := volume_number("", f.filename or "")[1])]
    name = title.strip() or min(names, key=len, default="") or Path(
        books[0].filename or "Volumes").stem
    return SAFE_NAME_RE.sub("_", name).strip(" .") or "Volumes"


def _free_folder(path: Path) -> Path:
    """`path`, or "path (2)" and so on if a folder by that name is already there."""
    n = 1
    found = path
    while found.exists():
        n += 1
        found = path.with_name(f"{path.name} ({n})")
    return found


def _replaced_note(n: int) -> str:
    if not n:
        return "No captured chapter was replaced"
    return (f"The e-book replaced {n} captured chapter{'s' if n != 1 else ''}; "
            f"{'they stay' if n != 1 else 'it stays'} in the chapter's history")


async def _save_upload(dest_dir: Path, file: UploadFile) -> Path:
    name = SAFE_NAME_RE.sub("_", Path(file.filename or "upload.wacz").name).strip(" .")
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / name
    i = 1
    while dest.exists():
        dest = dest_dir / f"{Path(name).stem} ({i}){Path(name).suffix.lower()}"
        i += 1
    with dest.open("wb") as out:
        await run_in_threadpool(shutil.copyfileobj, file.file, out, 1024 * 1024)
    return dest


async def _import_uploaded_archive(session: Session, file: UploadFile) -> Novel:
    dest = await _save_upload(settings.library_dir / UPLOADS_DIR, file)
    return await run_in_threadpool(import_wacz, session, dest)


async def _add_uploaded_pages(session: Session, novel: Novel | None, files: list[UploadFile],
                              title: str = ""):
    data = [(Path(f.filename or "page.html").name, await f.read(MAX_PAGE_BYTES + 1))
            for f in files]
    return await run_in_threadpool(add_saved_pages, session, novel, data, title)


@app.post("/novel/{novel_id}/pages")
async def upload_pages(session: SessionDep, novel_id: int, files: list[UploadFile]):
    """Saved web pages as chapters of this novel."""
    novel = get_novel(session, novel_id)
    pages = [f for f in files if is_saved_page(f.filename or "")]
    if not pages:
        return flash_redirect(f"/novel/{novel_id}",
                              "Choose saved web pages (.html, .htm or .mhtml)", error=True)
    report = await _add_uploaded_pages(session, novel, pages)
    return flash_redirect(f"/novel/{novel_id}", report.summary(),
                          error=not report.actions and not report.metadata)


# -- novel -------------------------------------------------------------------


# Chapters listed per page of a novel's chapter list: a long list is slow to build and to
# show, more so the editing one.
CHAPTER_PAGE = 200


def chapter_page_label(chapters) -> str:
    """What a page of the chapter list holds: its chapter numbers, or else positions."""
    first, end = chapters[0], chapters[-1]
    if first.number is None or end.number is None:
        return f"{first.position + 1}–{end.position + 1}"
    label = (f"{format_chapter_number(first.number)}–"
             f"{format_chapter_number(end.number)}")
    return f"{label} ({first.season_label})" if first.season_label else label


@app.get("/novel/{novel_id}", response_class=HTMLResponse)
def novel_page(request: Request, session: SessionDep, novel_id: int, hidden: bool = False,
               page: int = 0, at: int | None = None):
    """page counts from 1. Without one, the list opens on the page with chapter `at`, or
    else with your place."""
    novel = get_novel(session, novel_id)
    chapters = visible_chapters(session, novel_id, include_hidden=hidden)
    hidden_count = session.exec(
        select(func.count(Chapter.id)).where(Chapter.novel_id == novel_id, Chapter.hidden == True)  # noqa: E712
    ).one()
    last = session.get(Chapter, novel.last_chapter_id) if novel.last_chapter_id else None
    left = chapters_left(session, [novel_id]).get(novel_id, 0)
    shown = [c for c in chapters if not c.hidden]
    words_left = sum(c.word_count for c in shown if last and c.position > last.position)
    gaps = novel_gaps(session, novel_id).get(novel_id, [])
    main = [c for c in chapters if c.number is not None and c.season != SIDE_SEASON]
    first_season = min((c.season or 0 for c in main), default=0)
    numbered = [c.number for c in main if (c.season or 0) == first_season]
    pages = [chapters[i:i + CHAPTER_PAGE] for i in range(0, len(chapters), CHAPTER_PAGE)]
    if not 1 <= page <= len(pages):
        # The page with chapter `at` or your place, or where it would be if it's hidden.
        want = (session.exec(select(Chapter.position).where(
            Chapter.id == at, Chapter.novel_id == novel_id)).first() if at else None)
        if want is None and last:
            want = last.position
        page = next((i + 1 for i, p in enumerate(pages)
                     if want is not None and p[-1].position >= want), 1)
    return templates.TemplateResponse(
        request,
        "novel.html",
        {"novel": novel, "chapters": chapters, "last": last, "show_hidden": hidden,
         "page": page, "page_chapters": pages[page - 1] if pages else [],
         "pages": [chapter_page_label(p) for p in pages] if len(pages) > 1 else [],
         "left": left, "new": new_count(novel, left), "statuses": STATUSES,
         "words_left": words_left, "words_total": sum(c.word_count for c in shown),
         "titles": translate.kept_titles(session, novel.id) if novel.translate else {},
         "hidden_count": hidden_count, "gaps": gaps,
         "total_chapters": (len(chapters) if hidden else len(chapters) + hidden_count),
         "archive_exists": has_archive(novel)
         and (settings.library_dir / novel.wacz_path).is_file(),
         "volume_folder": has_archive(novel) and novel.wacz_path.endswith("/"),
         "combine_into": session.exec(
             select(Novel).where(col(Novel.wacz_path).startswith(BROWSER_PREFIX))
             .order_by(Novel.title)).all()
         if has_archive(novel) and session.exec(select(Chapter.id).where(
             Chapter.novel_id == novel_id, Chapter.origin != "archive").limit(1)).first() is None
         else [],
         "wacz_chapters_deletable": wacz_archive(novel),
         "deleted_count": len(novel.deleted_urls or []),
         "missing_total": missing_count(gaps),
         "missing_reasons": reason_counts(gaps),
         "gaps_before": gaps_before(chapters, gaps),
         "first_number": int(min(numbered)) if numbered else None,
         "has_images": session.exec(select(Chapter.id).where(
             Chapter.novel_id == novel_id, ~col(Chapter.url).startswith("epub:"),
             func.instr(Chapter.content_html, "<img") > 0).limit(1)).first() is not None,
         "image_fetch": fetch_status(novel_id),
         "seasons": novel_seasons(session, novel_id) if hidden else [],
         "versions": version_counts(session, novel_id) if hidden else {}},
    )


def version_counts(session: Session, novel_id: int) -> dict[int, int]:
    """Earlier versions per chapter id."""
    return dict(session.exec(
        select(ChapterVersion.chapter_id, func.count(ChapterVersion.id))
        .where(ChapterVersion.novel_id == novel_id,
               ChapterVersion.chapter_id != None)  # noqa: E711
        .group_by(ChapterVersion.chapter_id)).all())


@app.post("/novel/{novel_id}/metadata/fetch")
def metadata_fetch(session: SessionDep, novel_id: int, url: Annotated[str, Form()]):
    novel = get_novel(session, novel_id)
    try:
        meta = fetch_series(url)
    except MetadataError as e:
        return flash_redirect(f"/novel/{novel_id}", str(e), error=True)
    apply_metadata(novel, meta, "fetch")
    session.commit()
    return flash_redirect(f"/novel/{novel_id}", "Metadata updated from NovelUpdates")


@app.post("/novel/{novel_id}/metadata/upload")
async def metadata_upload(session: SessionDep, novel_id: int, file: UploadFile,
                          url: Annotated[str, Form()] = ""):
    novel = get_novel(session, novel_id)
    raw = await file.read(10 * 1024 * 1024)
    try:
        meta = parse_series_page(raw.decode("utf-8", errors="replace"), url.strip())
    except MetadataError as e:
        return flash_redirect(f"/novel/{novel_id}", str(e), error=True)
    await run_in_threadpool(apply_metadata, novel, meta, "upload")
    session.commit()
    return flash_redirect(f"/novel/{novel_id}", "Metadata imported from saved page")


@app.post("/novel/{novel_id}/metadata/edit")
def metadata_edit(
    session: SessionDep,
    novel_id: int,
    title: Annotated[str, Form()],
    authors: Annotated[str, Form()] = "",
    genres: Annotated[str, Form()] = "",
    tags: Annotated[str, Form()] = "",
    status: Annotated[str, Form()] = "",
):
    novel = get_novel(session, novel_id)

    def split(s: str) -> list[str]:
        return [x.strip() for x in s.split(",") if x.strip()]

    novel.title = title.strip() or novel.title
    novel.authors, novel.genres, novel.tags = split(authors), split(genres), split(tags)
    novel.status = status.strip() or None
    novel.metadata_source = novel.metadata_source or "manual"
    session.commit()
    return flash_redirect(f"/novel/{novel_id}", "Saved")


@app.post("/novel/{novel_id}/reimport")
async def reimport(session: SessionDep, novel_id: int):
    novel = get_novel(session, novel_id)
    if not has_archive(novel):
        return flash_redirect(f"/novel/{novel_id}", "This novel has no archive to re-import",
                              error=True)
    path = settings.library_dir / novel.wacz_path
    if not path.exists():
        return flash_redirect(f"/novel/{novel_id}", "Archive file is missing", error=True)
    novel = await run_in_threadpool(import_wacz, session, path, True)
    if novel.import_error:
        return flash_redirect(f"/novel/{novel_id}", novel.import_error, error=True)
    return flash_redirect(f"/novel/{novel_id}", f"Re-imported {len(novel.chapters)} chapters")


@app.post("/novel/{novel_id}/combine")
def combine_novel(session: SessionDep, novel_id: int, into: Annotated[int, Form()]):
    """Make this novel's archive (e.g. a folder of volumes copied into the library) part of
    a novel captured from the browser."""
    source = get_novel(session, novel_id)
    target = get_novel(session, into)
    title = source.title
    try:
        replaced = combine(session, source, target)
    except CannotCombine as e:
        return flash_redirect(f"/novel/{novel_id}", str(e), error=True)
    return flash_redirect(f"/novel/{target.id}",
                          f"Combined “{title}” into this novel; {len(target.chapters)} "
                          f"chapters in all. " + (_replaced_note(replaced) if replaced else ""))


@app.post("/novel/{novel_id}/delete")
def delete_novel(session: SessionDep, novel_id: int,
                 delete_file: Annotated[bool, Form()] = False):
    """Delete a novel that has no chapters (e.g. created from NovelUpdates but never filled,
    or an archive nothing could be imported from)."""
    novel = get_novel(session, novel_id)
    count = session.exec(select(func.count(Chapter.id)).where(Chapter.novel_id == novel_id)).one()
    if count:
        return flash_redirect(f"/novel/{novel_id}",
                              "Only novels without chapters can be deleted", error=True)
    title = novel.title
    if has_archive(novel):
        path = settings.library_dir / novel.wacz_path  # a symlink: only the link goes
        if delete_file and path.is_file() and ".." not in Path(novel.wacz_path).parts:
            try:
                path.unlink()
            except OSError as e:
                return flash_redirect(f"/novel/{novel_id}",
                                      f"Couldn't delete the archive file: {e.strerror}", error=True)
    if novel.cover_file:
        (settings.covers_dir / novel.cover_file).unlink(missing_ok=True)
    delete_captures(novel.id)
    delete_versions(session, novel.id)
    for rule in session.exec(select(TrimRule).where(TrimRule.novel_id == novel_id)).all():
        session.delete(rule)
    for term in glossary_terms(session, novel_id):
        session.delete(term)
    for t in session.exec(select(Translation).where(Translation.novel_id == novel_id)).all():
        session.delete(t)
    session.delete(novel)
    session.commit()
    return flash_redirect("/", f"Deleted “{title}”")


@app.post("/novel/{novel_id}/progress/reset")
def reset_progress(session: SessionDep, novel_id: int):
    novel = get_novel(session, novel_id)
    novel.last_chapter_id, novel.last_position, novel.last_read_at = None, 0.0, None
    novel.left_when_read = None
    session.commit()
    return flash_redirect(f"/novel/{novel_id}", "Progress reset")


@app.post("/novel/{novel_id}/status")
def set_reading_status(session: SessionDep, novel_id: int,
                       status: Annotated[str, Form()] = ""):
    novel = get_novel(session, novel_id)
    if status and status not in STATUSES:
        raise HTTPException(400, "Unknown reading status")
    novel.reading_status = status or None
    session.commit()
    return flash_redirect(f"/novel/{novel_id}",
                          f"Marked as {STATUSES[status]}" if status else "Removed from your lists")


@app.post("/novel/{novel_id}/translate")
def set_translate(session: SessionDep, novel_id: int, on: Annotated[bool, Form()] = False):
    novel = get_novel(session, novel_id)
    service = translate.service()
    if on and service is None:
        return flash_redirect(f"/novel/{novel_id}", "No translation service is set up", error=True)
    novel.translate = on
    session.commit()
    return flash_redirect(f"/novel/{novel_id}",
                          f"Chapters will be translated by {service.name} as you read them"
                          if on else "Chapters are shown untranslated")


def wacz_archive(novel: Novel) -> bool:
    """Whether the novel's archive is a WACZ, whose chapters can be deleted (an e-book's are
    hidden instead)."""
    return has_archive(novel) and novel.wacz_path.lower().endswith(".wacz")


@app.post("/chapter/{chapter_id}/delete")
def delete_chapter(session: SessionDep, chapter_id: int):
    """Delete a chapter sent from the browser, or one from a WACZ. Re-imports of the archive
    leave out its page, and the pages of the archive chapters a capture replaced (in its
    history), so it doesn't come back."""
    ch = session.get(Chapter, chapter_id)
    if ch is None:
        raise HTTPException(404)
    novel = get_novel(session, ch.novel_id)
    # Back to the same page of the list: the one with the chapter before.
    near = session.exec(select(Chapter.id).where(
        Chapter.novel_id == novel.id, Chapter.position < ch.position)
        .order_by(Chapter.position.desc())).first()
    back = f"/novel/{novel.id}?hidden=1" + (f"&at={near}#ch-{near}" if near else "")
    if ch.origin != "browser" and not wacz_archive(novel):
        return flash_redirect(back, "Chapters from an e-book can't be deleted; hide them instead",
                              error=True)
    before = new_chapters(session, novel)
    versions = session.exec(select(ChapterVersion).where(ChapterVersion.chapter_id == ch.id)).all()
    if has_archive(novel):
        pages = [ch.url, *(v.fields.get("url") for v in versions
                           if v.fields.get("origin", "archive") != "browser")]
        known = set(novel.deleted_urls or [])
        novel.deleted_urls = [*known, *dict.fromkeys(
            k for k in (_url_key(u) for u in pages if u) if k not in known)]
    if ch.capture_file and ".." not in Path(ch.capture_file).parts:
        (settings.data_dir / ch.capture_file).unlink(missing_ok=True)
    for v in versions:
        session.delete(v)
    if novel.last_chapter_id == ch.id:
        # Your place moves to the end of the chapter before, so Continue opens the next one.
        prev = session.exec(select(Chapter).where(
            Chapter.novel_id == novel.id, Chapter.hidden == False,  # noqa: E712
            Chapter.position < ch.position).order_by(Chapter.position.desc())).first()
        novel.last_chapter_id = prev.id if prev else None
        novel.last_position = 1.0 if prev else 0.0
    title = ch.title
    session.delete(ch)
    keep_new(session, novel, before)
    session.commit()
    note = " Re-imports of the archive leave it out." if has_archive(novel) else ""
    return flash_redirect(back, f"“{title}” deleted.{note}")


@app.post("/novel/{novel_id}/restore-deleted")
async def restore_deleted(session: SessionDep, novel_id: int):
    """Bring back the archive's deleted chapters: forget them, and re-import."""
    novel = get_novel(session, novel_id)
    path = settings.library_dir / novel.wacz_path if has_archive(novel) else None
    if path is None or not path.exists():
        return flash_redirect(f"/novel/{novel_id}?hidden=1", "Archive file is missing", error=True)
    count = len(novel.deleted_urls or [])
    novel.deleted_urls = []
    session.commit()
    await run_in_threadpool(import_wacz, session, path, True)
    return flash_redirect(f"/novel/{novel_id}?hidden=1",
                          f"Brought back what the archive has of {count} deleted "
                          f"page{'s' if count != 1 else ''}")


@app.post("/chapter/{chapter_id}/toggle-hidden")
def toggle_hidden(session: SessionDep, chapter_id: int):
    ch = session.get(Chapter, chapter_id)
    if ch is None:
        raise HTTPException(404)
    novel = get_novel(session, ch.novel_id)
    before = new_chapters(session, novel)
    ch.hidden = not ch.hidden
    keep_new(session, novel, before)
    session.commit()
    return flash_redirect(f"/novel/{ch.novel_id}?hidden=1&at={ch.id}#ch-{ch.id}")


CHAPTER_NUMBER_RE = re.compile(
    r"^\s*(\d+(?:\.\d+)?)(?:\s*-\s*(\d{1,2})|\s*(?:–|—|~|\.\.|to)\s*(\d+))?\s*$", re.I)


def parse_chapter_number(text: str) -> tuple[float, float | None]:
    """(number, last number covered) from '12', '12.5', '207-2' (part 2 of chapter 207, as
    the importer numbers it) or '96 to 97' / '96–97' (a post covering chapters 96 and 97)."""
    m = CHAPTER_NUMBER_RE.match(text)
    if not m:
        raise ValueError(text)
    number = float(m.group(1))
    if m.group(2):
        return number + int(m.group(2)) / 1000, None
    if m.group(3):
        end = float(m.group(3))
        if number != int(number) or end <= number:
            raise ValueError(text)
        return number, end
    return number, None


def format_chapter_number(number: float | None, end: float | None = None) -> str:
    """Inverse of parse_chapter_number: 207.002 -> '207-2', 12.5 -> '12.5', (96, 97) ->
    '96–97'."""
    if number is None:
        return ""
    if end is not None and end > number:
        return f"{number:g}–{end:g}"
    part = round((number - int(number)) * 1000)
    if 0 < part < 100 and abs(number - int(number) - part / 1000) < 1e-9:
        return f"{int(number)}-{part}"
    return f"{number:g}"


templates.env.filters["chapter_number"] = format_chapter_number


def format_captured(ts: str) -> str:
    """'20261111044932' or '2026-11-11T04:49:32Z' -> '2026-11-11'."""
    if len(ts) >= 8 and ts[:8].isdigit():
        return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
    return ts[:10]


templates.env.filters["captured"] = format_captured


def novel_seasons(session: Session, novel_id: int) -> list[tuple[int, str]]:
    rows = session.exec(
        select(Chapter.season, Chapter.season_label)
        .where(Chapter.novel_id == novel_id, Chapter.season != None)  # noqa: E711
        .distinct()
    ).all()
    return sorted({(s, label) for s, label in rows}, key=lambda r: r[0])


@app.post("/chapter/{chapter_id}/edit")
def edit_chapter(
    session: SessionDep,
    chapter_id: int,
    title: Annotated[str, Form()] = "",
    number: Annotated[str, Form()] = "",
    season: Annotated[str, Form()] = "auto",
    reset: Annotated[str, Form()] = "",
):
    ch = session.get(Chapter, chapter_id)
    if ch is None:
        raise HTTPException(404)
    back = f"/novel/{ch.novel_id}?hidden=1&at={ch.id}#ch-{ch.id}"
    novel = get_novel(session, ch.novel_id)
    new_before = new_chapters(session, novel)
    if reset:
        title, number, season = "", "", "auto"
    error = set_chapter_details(session, ch, title, number, season)
    if error:
        return flash_redirect(back, error, error=True)
    reorder_chapters(session, novel, new_before)
    session.commit()
    return flash_redirect(back, "Chapter reset" if reset else "Chapter saved")


DETAILS = ("title", "custom_title", "number", "number_end", "custom_number", "season",
           "season_label", "custom_season")


def set_chapter_details(session: Session, ch: Chapter, title: str, number: str,
                        season: str) -> str | None:
    """Set the chapter's title, number and section as edited; an empty title or number,
    or season "auto", is the detected one. Returns what's wrong, if anything (nothing
    is changed then)."""
    number = number.strip()
    value = end = None
    if number:
        try:
            value, end = parse_chapter_number(number)
        except ValueError:
            return f"“{number}” isn't a chapter number (e.g. 12, 12.5, 207-2 or 96 to 97)"
    wanted, labels = None, {}
    if season not in ("auto", "none"):
        labels = dict(novel_seasons(session, ch.novel_id))
        try:
            wanted = int(season)
        except ValueError:
            wanted = -1
        if wanted not in labels:
            return "Unknown season"

    auto_title = ch.auto_title or ch.title
    title = title.strip()
    if title and title != auto_title:
        ch.title, ch.custom_title = title, True
    else:
        ch.title, ch.custom_title = auto_title, False

    if number:
        ch.number, ch.number_end = value, end
        ch.custom_number = (value, end) != (ch.auto_number, ch.auto_number_end)
    else:
        ch.number, ch.number_end, ch.custom_number = ch.auto_number, ch.auto_number_end, False

    if season == "auto":
        ch.season, ch.season_label, ch.custom_season = (
            ch.auto_season, ch.auto_season_label, False)
    elif season == "none":  # out of every section: the main story's order
        ch.season, ch.season_label = None, ""
        ch.custom_season = ch.auto_season is not None
    else:
        ch.season, ch.season_label = wanted, labels[wanted]
        ch.custom_season = wanted != ch.auto_season
    session.add(ch)
    return None


def reorder_chapters(session: Session, novel: Novel, new_before: int) -> None:
    """After a chapter's number or section changed: the novel's chapters in order again,
    without your edit counting as new chapters."""
    session.flush()
    chapters = list(session.exec(select(Chapter).where(Chapter.novel_id == novel.id)).all())
    resequence(chapters)
    keep_new(session, novel, new_before)


# -- reader ------------------------------------------------------------------


@app.get("/novel/{novel_id}/read", response_class=HTMLResponse)
def continue_reading(session: SessionDep, novel_id: int):
    novel = get_novel(session, novel_id)
    chapters = visible_chapters(session, novel_id)
    if not chapters:
        return flash_redirect(f"/novel/{novel_id}", "No chapters to read", error=True)
    target = next((c for c in chapters if c.id == novel.last_chapter_id), chapters[0])
    return RedirectResponse(f"/chapter/{target.id}", status_code=303)


@app.get("/chapter/{chapter_id}", response_class=HTMLResponse)
def reader(request: Request, session: SessionDep, chapter_id: int, original: bool = False,
           translate_: Annotated[bool | None, Query(alias="translate")] = None):
    ch = session.get(Chapter, chapter_id)
    if ch is None:
        raise HTTPException(404, "Chapter not found")
    novel = get_novel(session, ch.novel_id)
    toc = visible_chapters(session, novel.id)
    ids = [c.id for c in toc]
    idx = ids.index(ch.id) if ch.id in ids else None
    prev_id = ids[idx - 1] if idx else None
    next_id = ids[idx + 1] if idx is not None and idx + 1 < len(ids) else None
    resume = novel.last_position if novel.last_chapter_id == ch.id else 0.0
    # Jump to chapter: the chapters of this one's page of the chapter list, and the first
    # chapter of each other page.
    pages = [toc[i:i + CHAPTER_PAGE] for i in range(0, len(toc), CHAPTER_PAGE)]
    here = idx // CHAPTER_PAGE if idx is not None else None
    jumps = [(p[0].id, chapter_page_label(p)) for p in pages]
    rules = compile_rules(trim_rules(session, novel.id))
    content, trimmed = ch.content_html, 0
    if rules and not original:
        content, trimmed = apply_rules(ch.content_html, rules)
    # Machine translation: for the whole novel, or this chapter (?translate=1), or not (=0).
    # The original text (?original=1) is never translated.
    translated_by = translate_error = None
    title = ch.title
    wants = novel.translate if translate_ is None else translate_
    if wants and not original and translate.service():
        try:
            done = translate.translate_chapter(session, novel.id, ch.url, ch.title, content)
            content, title = done.content_html, done.title
            translated_by = translate.service().name
        except translate.TranslationError as e:
            translate_error = str(e)
            log.warning("Couldn't translate chapter %s: %s", ch.id, e)
    content = resolve_images(session, novel, content)
    terms = glossary_terms(session, novel.id)
    content, found = mark_terms(content, compile_terms(terms))
    by_id = {t.id: t for t in terms}
    glossary = {t: {"term": by_id[t].term, "category": by_id[t].category,
                    "description": by_id[t].description, "aliases": by_id[t].aliases,
                    "ignore_case": by_id[t].ignore_case} for t in found}
    # Warn when the next chapter skips numbers (e.g. 128 -> 130), and list chapters known
    # to exist after the last one.
    gaps_ahead = []
    if ch.number is not None and idx is not None:
        nxt = toc[idx + 1] if next_id is not None else None
        if nxt is None or (nxt.number is not None and nxt.season == ch.season):
            limit = nxt.number if nxt is not None else float("inf")
            gaps_ahead = [g for g in novel_gaps(session, novel.id).get(novel.id, [])
                          if g.season == ch.season and ch.number < g.start and g.end < limit]
    return templates.TemplateResponse(
        request,
        "reader.html",
        {"novel": novel, "chapter": ch, "toc_total": len(toc), "index": idx,
         "toc": pages[here] if here is not None else toc,
         "toc_before": jumps[:here] if here is not None else [],
         "toc_after": jumps[here + 1:] if here is not None else [],
         "prev": toc[idx - 1] if prev_id else None, "next": toc[idx + 1] if next_id else None,
         "prev_id": prev_id, "next_id": next_id, "resume": resume, "gaps_ahead": gaps_ahead,
         "content": content, "trimmed": trimmed, "original": original,
         "translated_by": translated_by, "translate_error": translate_error, "title": title,
         "titles": translate.kept_titles(session, novel.id) if translated_by else {},
         "translate_param": translate_,
         "glossary": glossary, "has_glossary": bool(terms),
         "glossary_names": [(t.id, t.term) for t in terms],
         "has_rules": bool(rules),
         "versions": version_counts(session, novel.id).get(ch.id, 0)},
    )


def _chapter_versions(session: Session, ch: Chapter) -> list[ChapterVersion]:
    return list(session.exec(
        select(ChapterVersion).where(ChapterVersion.chapter_id == ch.id,
                                     ChapterVersion.novel_id == ch.novel_id)
        .order_by(col(ChapterVersion.saved_at).desc(), col(ChapterVersion.id).desc())).all())


@app.get("/chapter/{chapter_id}/history", response_class=HTMLResponse)
def chapter_history(request: Request, session: SessionDep, chapter_id: int,
                    show: int | None = None):
    """The chapter's earlier versions (before captures or restores replaced it)."""
    ch = session.get(Chapter, chapter_id)
    if ch is None:
        raise HTTPException(404, "Chapter not found")
    versions = _chapter_versions(session, ch)
    shown = next((v for v in versions if v.id == show), None)
    novel = get_novel(session, ch.novel_id)
    return templates.TemplateResponse(
        request, "history.html",
        {"novel": novel, "chapter": ch, "versions": versions, "shown": shown,
         "shown_html": resolve_images(session, novel, shown.content_html) if shown else ""})


@app.get("/chapter/{chapter_id}/text", response_class=HTMLResponse)
def chapter_text(request: Request, session: SessionDep, chapter_id: int):
    """The chapter editor: its text as imported or last edited, before trim rules."""
    ch = session.get(Chapter, chapter_id)
    if ch is None:
        raise HTTPException(404, "Chapter not found")
    novel = get_novel(session, ch.novel_id)
    rules = compile_rules(trim_rules(session, novel.id))
    trimmed = apply_rules(ch.content_html, rules)[1] if rules else 0
    return templates.TemplateResponse(
        request, "chapter_text.html",
        {"novel": novel, "chapter": ch, "trimmed": trimmed,
         "content": editable_images(session, novel, ch.content_html),
         "seasons": novel_seasons(session, novel.id),
         "versions": version_counts(session, novel.id).get(ch.id, 0)})


@app.post("/chapter/{chapter_id}/text")
def save_chapter_text(session: SessionDep, chapter_id: int,
                      html: Annotated[str, Form()] = "",
                      details: Annotated[bool, Form()] = False,
                      title: Annotated[str, Form()] = "",
                      number: Annotated[str, Form()] = "",
                      season: Annotated[str, Form()] = "auto"):
    """Save edited text, and with `details` the title, number and section (empty, or
    "auto", for the detected ones). The text before goes into the chapter's history."""
    ch = session.get(Chapter, chapter_id)
    if ch is None:
        raise HTTPException(404, "Chapter not found")
    new = sanitize(restore_image_sources(html)).strip()
    text_changed = new != sanitize(ch.content_html).strip()
    if text_changed and not text_length(new) and "<img" not in new:
        return flash_redirect(f"/chapter/{ch.id}/text",
                              "The chapter would be empty. To drop it, hide it in the "
                              "chapter list instead.", error=True)
    novel = get_novel(session, ch.novel_id)
    new_before = new_chapters(session, novel)
    before = [getattr(ch, f) for f in DETAILS]
    if details:
        error = set_chapter_details(session, ch, title, number, season)
        if error:
            return flash_redirect(f"/chapter/{ch.id}/text", error, error=True)
    details_changed = [getattr(ch, f) for f in DETAILS] != before
    if not text_changed and not details_changed:
        return flash_redirect(f"/chapter/{ch.id}", "No changes")
    if text_changed:
        save_version(session, ch, "Replaced by your edit")
        ch.content_html, ch.char_count, ch.custom_content = new, text_length(new), True
    if details_changed:
        reorder_chapters(session, novel, new_before)
    session.commit()
    return flash_redirect(f"/chapter/{ch.id}", "Chapter saved")


@app.post("/chapter/{chapter_id}/history/{version_id}/restore")
def restore_chapter_version(session: SessionDep, chapter_id: int, version_id: int):
    """Put an earlier version back. The current one becomes a version, so this can be
    undone the same way."""
    ch = session.get(Chapter, chapter_id)
    v = session.get(ChapterVersion, version_id)
    if ch is None or v is None or v.chapter_id != ch.id:
        raise HTTPException(404, "Version not found")
    when = v.saved_at.strftime("%Y-%m-%d %H:%M")
    novel = get_novel(session, ch.novel_id)
    new_before = new_chapters(session, novel)
    save_version(session, ch, f"Replaced by restoring the version from {when}")
    restore_version(ch, v)
    session.delete(v)
    session.flush()
    resequence(list(session.exec(select(Chapter).where(Chapter.novel_id == ch.novel_id)).all()))
    keep_new(session, novel, new_before)
    session.commit()
    return flash_redirect(f"/chapter/{ch.id}", f"Restored the version from {when}")


class Progress(BaseModel):
    chapter_id: int
    position: float = 0.0


@app.post("/api/progress")
def save_progress(session: SessionDep, p: Progress):
    ch = session.get(Chapter, p.chapter_id)
    if ch is None:
        raise HTTPException(404)
    novel = get_novel(session, ch.novel_id)
    novel.last_chapter_id = ch.id
    novel.last_position = min(max(p.position, 0.0), 1.0)
    novel.last_read_at = utcnow()
    note_read(session, novel)
    session.commit()
    return {"ok": True}


@app.get("/api/define")
def define_word(word: str, lang: str = ""):
    """Definitions of a word selected in the reader (see dictionary.py)."""
    if not settings.definitions:
        raise HTTPException(404, "Looking up words is turned off")
    if not word.strip() or len(word) > 200:
        raise HTTPException(400, "Select a word to look up")
    try:
        found = dictionary.define(word, lang[:8])
    except dictionary.Unavailable as e:
        log.warning("Looking up %r: %s", word, e)
        raise HTTPException(502, "Wiktionary can't be reached right now") from e
    if found is None:
        raise HTTPException(404, "Wiktionary has no definition for this")
    return found


# -- trimming ----------------------------------------------------------------


def trim_rules(session: Session, novel_id: int) -> list[TrimRule]:
    """Rules for one novel plus rules that apply to every novel."""
    return list(session.exec(
        select(TrimRule)
        .where(or_(TrimRule.novel_id == novel_id, TrimRule.novel_id == None))  # noqa: E711
        .order_by(TrimRule.created_at)
    ).all())


# -- glossary ----------------------------------------------------------------


def glossary_terms(session: Session, novel_id: int) -> list[GlossaryTerm]:
    return list(session.exec(select(GlossaryTerm).where(GlossaryTerm.novel_id == novel_id)
                             .order_by(func.lower(GlossaryTerm.term))).all())


@app.get("/novel/{novel_id}/glossary", response_class=HTMLResponse)
def glossary_page(request: Request, session: SessionDep, novel_id: int, term: str = ""):
    novel = get_novel(session, novel_id)
    terms = glossary_terms(session, novel_id)
    categories = sorted({t.category for t in terms if t.category}, key=str.casefold)
    groups = [(c, [t for t in terms if t.category == c]) for c in categories]
    if any(not t.category for t in terms):
        groups.append(("", [t for t in terms if not t.category]))
    return templates.TemplateResponse(
        request, "glossary.html",
        {"novel": novel, "groups": groups, "count": len(terms), "categories": categories,
         "new_term": term.strip()[:200]})


def _save_term(session: Session, t: GlossaryTerm, term: str, category: str, aliases: str,
               description: str, ignore_case: bool) -> str:
    """Check and store a term; returns how often it's found, for the message."""
    alias_list = split_aliases(aliases)
    rx = compile_term(term, alias_list, ignore_case)  # raises InvalidTerm
    t.term, t.category = re.sub(r"\s+", " ", term).strip(), category.strip()
    t.aliases, t.description, t.ignore_case = alias_list, description.strip(), ignore_case
    session.add(t)
    session.commit()
    found = mentions(rx, session.exec(select(Chapter.content_html).where(
        Chapter.novel_id == t.novel_id, Chapter.hidden == False)))  # noqa: E712
    return (f"“{t.term}” saved; it appears in {found} chapter{'s' if found != 1 else ''}"
            if found else f"“{t.term}” saved; no chapter mentions it yet")


@app.post("/novel/{novel_id}/glossary")
def glossary_add(session: SessionDep, novel_id: int, term: Annotated[str, Form()],
                 category: Annotated[str, Form()] = "", aliases: Annotated[str, Form()] = "",
                 description: Annotated[str, Form()] = "",
                 ignore_case: Annotated[bool, Form()] = False,
                 next: Annotated[str, Form()] = ""):
    get_novel(session, novel_id)
    back = safe_next(next, f"/novel/{novel_id}/glossary")
    existing = session.exec(select(GlossaryTerm).where(
        GlossaryTerm.novel_id == novel_id,
        func.lower(GlossaryTerm.term) == term.strip().lower())).first()
    if existing is not None:
        return flash_redirect(f"/novel/{novel_id}/glossary#term-{existing.id}",
                              f"“{existing.term}” is already in the glossary", error=True)
    try:
        msg = _save_term(session, GlossaryTerm(novel_id=novel_id, term=term), term, category,
                         aliases, description, ignore_case)
    except InvalidTerm as e:
        return flash_redirect(back, str(e), error=True)
    return flash_redirect(back, msg)


@app.post("/glossary/{term_id}/edit")
def glossary_edit(session: SessionDep, term_id: int, term: Annotated[str, Form()],
                  category: Annotated[str, Form()] = "", aliases: Annotated[str, Form()] = "",
                  description: Annotated[str, Form()] = "",
                  ignore_case: Annotated[bool, Form()] = False,
                  next: Annotated[str, Form()] = ""):
    t = session.get(GlossaryTerm, term_id)
    if t is None:
        raise HTTPException(404)
    back = safe_next(next, f"/novel/{t.novel_id}/glossary#term-{t.id}")
    try:
        msg = _save_term(session, t, term, category, aliases, description, ignore_case)
    except InvalidTerm as e:
        session.rollback()
        return flash_redirect(back, str(e), error=True)
    return flash_redirect(back, msg)


@app.post("/glossary/{term_id}/alias")
def glossary_alias(session: SessionDep, term_id: int, alias: Annotated[str, Form()],
                   next: Annotated[str, Form()] = ""):
    """Add another way a term is written, such as a name selected in the reader."""
    t = session.get(GlossaryTerm, term_id)
    if t is None:
        raise HTTPException(404)
    back = safe_next(next, f"/novel/{t.novel_id}/glossary#term-{t.id}")
    alias = re.sub(r"\s+", " ", alias).strip()[:200]
    if not alias:
        return flash_redirect(back, "Nothing to add: the name is empty", error=True)
    if alias.casefold() in {n.casefold() for n in [t.term, *t.aliases]}:
        return flash_redirect(back, f"“{t.term}” already has the name “{alias}”", error=True)
    try:
        msg = _save_term(session, t, t.term, t.category, "\n".join([*t.aliases, alias]),
                         t.description, t.ignore_case)
    except InvalidTerm as e:
        session.rollback()
        return flash_redirect(back, str(e), error=True)
    # "“Old Wen” saved; it appears in 3 chapters" -> "“Wen” added to “Old Wen”; it appears ..."
    return flash_redirect(back, f"“{alias}” added to “{t.term}”;" + msg.partition(";")[2])


@app.post("/glossary/{term_id}/delete")
def glossary_delete(session: SessionDep, term_id: int):
    t = session.get(GlossaryTerm, term_id)
    if t is None:
        raise HTTPException(404)
    novel_id, name = t.novel_id, t.term
    session.delete(t)
    session.commit()
    return flash_redirect(f"/novel/{novel_id}/glossary", f"“{name}” removed from the glossary")


def safe_next(url: str, fallback: str) -> str:
    # Only allow local redirects.
    return url if url.startswith("/") and not url.startswith("//") else fallback


@app.get("/novel/{novel_id}/trim", response_class=HTMLResponse)
def trim_page(request: Request, session: SessionDep, novel_id: int, pattern: str = ""):
    novel = get_novel(session, novel_id)
    rules = trim_rules(session, novel_id)
    texts = [
        re.sub(r"\s+", " ", html_lib.unescape(TAG_RE.sub(" ", html)))
        for html in session.exec(
            select(Chapter.content_html).where(Chapter.novel_id == novel_id)
        ).all()
    ]
    affected = {}
    for rule in rules:
        try:
            rx = compile_rule(rule.pattern, rule.is_regex, rule.ignore_case)
        except InvalidRule:
            affected[rule.id] = None
            continue
        affected[rule.id] = sum(1 for t in texts if rx.search(t))
    return templates.TemplateResponse(
        request,
        "trim.html",
        {"novel": novel, "rules": rules, "affected": affected, "modes": MODES,
         "chapter_total": len(texts), "pattern": pattern},
    )


@app.post("/trim")
def trim_add(
    session: SessionDep,
    pattern: Annotated[str, Form()],
    novel_id: Annotated[int, Form()],
    scope: Annotated[str, Form()] = "novel",
    mode: Annotated[str, Form()] = "text",
    is_regex: Annotated[bool, Form()] = False,
    ignore_case: Annotated[bool, Form()] = False,
    next: Annotated[str, Form()] = "",
):
    get_novel(session, novel_id)
    back = safe_next(next, f"/novel/{novel_id}/trim")
    if mode not in MODES:
        return flash_redirect(back, "Unknown trim mode", error=True)
    try:
        compile_rule(pattern, is_regex, ignore_case)
    except InvalidRule as e:
        return flash_redirect(back, str(e), error=True)
    session.add(TrimRule(
        novel_id=None if scope == "all" else novel_id,
        pattern=pattern if is_regex else pattern.strip(),
        is_regex=is_regex, ignore_case=ignore_case, mode=mode,
    ))
    session.commit()
    return flash_redirect(back, "Trim rule added")


def _get_rule(session: Session, rule_id: int) -> TrimRule:
    rule = session.get(TrimRule, rule_id)
    if rule is None:
        raise HTTPException(404, "Rule not found")
    return rule


@app.post("/trim/{rule_id}/toggle")
def trim_toggle(session: SessionDep, rule_id: int, next: Annotated[str, Form()] = "/"):
    rule = _get_rule(session, rule_id)
    rule.enabled = not rule.enabled
    session.commit()
    return flash_redirect(safe_next(next, "/"))


@app.post("/trim/{rule_id}/delete")
def trim_delete(session: SessionDep, rule_id: int, next: Annotated[str, Form()] = "/"):
    session.delete(_get_rule(session, rule_id))
    session.commit()
    return flash_redirect(safe_next(next, "/"), "Trim rule deleted")


# -- search ------------------------------------------------------------------


@app.get("/search", response_class=HTMLResponse)
def search(request: Request, session: SessionDep, q: str = "", novel: int | None = None):
    results = []
    q = q.strip()
    if len(q) >= 2:
        stmt = (
            select(Chapter, Novel.title)
            .join(Novel, Novel.id == Chapter.novel_id)
            .where(Chapter.hidden == False)  # noqa: E712
            .where(or_(col(Chapter.content_html).contains(q), col(Chapter.title).contains(q)))
            .order_by(Novel.title, Chapter.position)
            .limit(100)
        )
        if novel:
            stmt = stmt.where(Chapter.novel_id == novel)
        for ch, ntitle in session.exec(stmt).all():
            results.append({"chapter": ch, "novel_title": ntitle, "snippet": snippet(ch, q)})
    return templates.TemplateResponse(
        request, "search.html", {"q": q, "results": results, "novel_id": novel}
    )


TAG_RE = re.compile(r"<[^>]+>")


def snippet(ch: Chapter, q: str, width: int = 90) -> str:
    text = re.sub(r"\s+", " ", TAG_RE.sub(" ", ch.content_html))
    i = text.lower().find(q.lower())
    if i < 0:
        return text[: width * 2]
    start = max(0, i - width)
    return ("…" if start else "") + text[start : i + len(q) + width] + "…"


# -- signing in ------------------------------------------------------------


def signed_in_as(request: Request) -> tuple[str, str | None] | None:
    """How the request signed in, ("cookie" | "basic" | "header", name), or None."""
    return request.scope.get("state", {}).get("auth")


templates.env.globals["signed_in_as"] = signed_in_as


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str = "/"):
    if not auth.password():
        return RedirectResponse(safe_next(next, "/"), status_code=303)
    return templates.TemplateResponse(request, "login.html", {"next": safe_next(next, "/")})


@app.post("/login")
def login(request: Request, password: Annotated[str, Form()] = "",
          next: Annotated[str, Form()] = "/"):
    target = safe_next(next, "/")
    if not auth.password():
        return RedirectResponse(target, status_code=303)
    addr = request.client.host if request.client else "?"
    if auth.too_many_failures(addr):
        return templates.TemplateResponse(
            request, "login.html", {"next": target, "error":
                                    "Too many wrong passwords. Try again in a few minutes."},
            status_code=429)
    if not auth.check_password(password):
        auth.note_failure(addr)
        return templates.TemplateResponse(
            request, "login.html", {"next": target, "error": "That's not the password."},
            status_code=401)
    response = RedirectResponse(target, status_code=303)
    response.set_cookie(auth.COOKIE, auth.login_cookie(), max_age=auth.COOKIE_AGE,
                        path=request.scope.get("root_path") or "/", httponly=True,
                        samesite="lax", secure=request.url.scheme == "https")
    return response


@app.post("/logout")
def logout(request: Request):
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(auth.COOKIE, path=request.scope.get("root_path") or "/")
    return response


# -- installing Shelf as an app (PWA) ---------------------------------------


@app.get("/manifest.webmanifest")
def web_manifest():
    icons = [
        {"src": asset("icons/icon-192.png"), "sizes": "192x192", "type": "image/png"},
        {"src": asset("icons/icon-512.png"), "sizes": "512x512", "type": "image/png"},
        {"src": asset("icons/maskable-512.png"), "sizes": "512x512", "type": "image/png",
         "purpose": "maskable"},
    ]
    return JSONResponse(
        {"id": "/", "name": "Shelf", "short_name": "Shelf",
         "description": "Your web-novel archives and e-books, in one reader.",
         "start_url": "/", "scope": "/", "display": "standalone",
         "background_color": "#fafaf9", "theme_color": "#fafaf9", "icons": icons},
        media_type="application/manifest+json", headers={"Cache-Control": "no-cache"})


@app.get("/offline", response_class=HTMLResponse)
def offline_page(request: Request, session: SessionDep):
    """Reading offline: what this device keeps (in the browser, so the page fills it in)."""
    novels = session.exec(select(Novel).order_by(func.lower(Novel.title))).all()
    return templates.TemplateResponse(request, "offline_reading.html", {"novels": novels})


@app.get("/sw.js")
def service_worker():
    """The service worker, at the root so it covers every page. Its cache names change
    whenever it or the offline page does, so browsers pick up a new one."""
    stamp = "-".join(asset(name).rsplit("=", 1)[1] for name in ("sw.js", "offline.html"))
    script = (HERE / "static" / "sw.js").read_text(encoding="utf-8").replace("__VERSION__", stamp)
    return Response(script, media_type="text/javascript",
                    headers={"Cache-Control": "no-cache"})


@app.get("/healthz")
def healthz():
    # "version" is what to show ("0.2.0", or "0.2.0+g359f7ea" for a build that isn't a
    # release); "release" is the version number alone; "commit" the full hash, if known.
    return JSONResponse({"ok": True, **build_info()})


@app.get("/epub-image")
def epub_image(session: SessionDep, book: str, path: str):
    """An image inside an imported e-book (chapters link here instead of copying it)."""
    import mimetypes
    import zipfile

    from fastapi.responses import Response

    # The novel's own file, or a volume in its folder.
    folder = book.rsplit("/", 1)[0] + "/" if "/" in book else None
    novel = session.exec(select(Novel).where(Novel.wacz_path.in_([book, folder]))).first()
    if novel is None or not book.lower().endswith(".epub"):
        raise HTTPException(404)
    file = settings.library_dir / book  # `book` is a novel's file, as found by the scan
    if ".." in Path(book).parts or not file.is_file():
        raise HTTPException(404)
    mime = mimetypes.guess_type(path)[0] or ""
    if not mime.startswith("image/"):
        raise HTTPException(404)
    try:
        with zipfile.ZipFile(file) as z:
            data = z.read(path)
    except (KeyError, zipfile.BadZipFile, OSError) as e:
        raise HTTPException(404) from e
    # An SVG opened directly must not run scripts on Shelf's origin.
    return Response(data, media_type=mime, headers={
        "Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"})


@app.get("/covers/{name}")
def cover(name: str):
    from fastapi.responses import FileResponse

    path = (settings.covers_dir / name).resolve()
    if path.parent != settings.covers_dir.resolve() or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, headers={"Cache-Control": "public, max-age=604800, immutable"})


# -- browser extension API -------------------------------------------------
#
# The Shelf Capture extension sends pages exactly as the browser displayed them. With a
# password set, it sends the password with HTTP Basic auth (see auth.py).


class PagePayload(BaseModel):
    url: str
    html: str


class CoverPayload(BaseModel):
    data: str  # base64
    mime: str = "image/jpeg"


class NewNovel(BaseModel):
    title: str = ""
    novelupdates: PagePayload | None = None
    cover: CoverPayload | None = None


class MetadataPayload(PagePayload):
    cover: CoverPayload | None = None


class ChapterPayload(PagePayload):
    title: str = ""
    number: float | None = None
    dry_run: bool = False


def _decode_cover(cover: CoverPayload | None) -> tuple[bytes, str] | None:
    import base64

    if cover is None or not cover.mime.startswith("image/"):
        return None
    try:
        data = base64.b64decode(cover.data, validate=False)
    except ValueError:
        return None
    return (data, cover.mime) if data else None


def _novel_json(novel: Novel, chapters: int, last: float | None, score: int = 0) -> dict:
    return {"id": novel.id, "title": novel.title, "chapters": chapters,
            "last_number": last, "nu_url": novel.nu_url, "has_archive": has_archive(novel),
            "cover": f"/covers/{novel.cover_file}" if novel.cover_file else None,
            "url": f"/novel/{novel.id}", "match": score}


@app.get("/api/novels/{novel_id}/offline")
def api_offline_chapters(session: SessionDep, novel_id: int, ahead: int = 0):
    """What to save on a device for reading offline (see sw.js): every shown chapter, or
    with `ahead`, that many from your place on, the chapter you're on first."""
    novel = get_novel(session, novel_id)
    chapters = visible_chapters(session, novel_id)
    ids = [c.id for c in chapters]
    start = ids.index(novel.last_chapter_id) if novel.last_chapter_id in ids else 0
    picked = chapters[start:start + ahead] if ahead > 0 else chapters
    return {"id": novel.id, "title": novel.title, "url": f"/novel/{novel.id}",
            "place": novel.last_chapter_id if novel.last_chapter_id in ids else None,
            "total": len(chapters),
            "chapters": [{"id": c.id, "title": c.title, "url": f"/chapter/{c.id}",
                          "season": c.season_label or ""} for c in picked]}


@app.get("/api/novels")
def api_novels(session: SessionDep, url: str = "", title: str = ""):
    """Novels for the extension's picker; with `url`, best match for that page first.
    `identified` is the novel the page surely belongs to (see identify_novel), if any."""
    stats = {nid: (n, last) for nid, n, last in session.exec(
        select(Chapter.novel_id, func.count(Chapter.id),
               func.max(func.coalesce(Chapter.number_end, Chapter.number)))
        .group_by(Chapter.novel_id)).all()}
    urls: dict[int, list[str]] = {}
    if url:
        host = urlsplit(url).hostname or ""
        for nid, u in session.exec(select(Chapter.novel_id, Chapter.url)
                                   .where(col(Chapter.url).contains(host))).all():
            urls.setdefault(nid, []).append(u)
    nu_match = novel_by_nu_url(session, url) if is_series_url(url) else None
    out, scored = [], []
    for novel in session.exec(select(Novel)).all():
        n, last = stats.get(novel.id, (0, None))
        score = match_score(url, urls.get(novel.id, [])) if url else 0
        if nu_match is novel:
            score = 1000
        out.append(_novel_json(novel, n, last, score))
        scored.append((novel, score))
    out.sort(key=lambda d: (-d["match"], d["title"].casefold()))
    found = identify_novel(url, title, scored) if url and not is_series_url(url) else None
    return {"novels": out, "identified": found.id if found else None}


@app.post("/api/novels")
async def api_create_novel(session: SessionDep, body: NewNovel):
    meta = None
    if body.novelupdates is not None:
        try:
            meta = parse_series_page(body.novelupdates.html, body.novelupdates.url)
        except MetadataError as e:
            raise HTTPException(422, str(e)) from e
        existing = novel_by_nu_url(session, meta.url or body.novelupdates.url)
        if existing is not None:
            return JSONResponse({"novel": _novel_json(existing, len(existing.chapters), None),
                                 "created": False}, status_code=200)
    novel = create_novel(session, body.title or (meta.title if meta else ""))
    if meta is not None:
        await run_in_threadpool(apply_metadata, novel, meta, "upload",
                                _decode_cover(body.cover))
        session.commit()
    return JSONResponse({"novel": _novel_json(novel, 0, None), "created": True},
                        status_code=201)


@app.post("/api/novels/{novel_id}/metadata")
async def api_novel_metadata(session: SessionDep, novel_id: int, body: MetadataPayload):
    novel = get_novel(session, novel_id)
    try:
        meta = parse_series_page(body.html, body.url)
    except MetadataError as e:
        raise HTTPException(422, str(e)) from e
    await run_in_threadpool(apply_metadata, novel, meta, "upload", _decode_cover(body.cover))
    session.commit()
    return {"novel": _novel_json(novel, len(novel.chapters), None)}


@app.post("/api/novels/{novel_id}/chapters")
async def api_add_chapter(session: SessionDep, novel_id: int, body: ChapterPayload):
    novel = get_novel(session, novel_id)
    try:
        result = await run_in_threadpool(add_chapter, session, novel, body.url, body.html,
                                         body.title, body.number, body.dry_run)
    except CaptureError as e:
        raise HTTPException(422, str(e)) from e
    ch = result.chapter
    wanted = [] if body.dry_run else await run_in_threadpool(
        wanted_images, session, novel, ch.content_html)
    return {
        "action": result.action,
        "images_wanted": wanted,
        "replaced_title": result.replaced_title,
        "other_page": result.other_page,
        "dry_run": body.dry_run,
        "chapter": {"id": ch.id, "title": ch.title, "number": ch.number,
                    "number_end": ch.number_end,
                    "season_label": ch.season_label, "chars": ch.char_count,
                    "url": f"/chapter/{ch.id}" if ch.id else None},
        "novel": {"id": novel.id, "title": novel.title, "url": f"/novel/{novel.id}"},
    }


def _captured_json(session: Session, ch: Chapter) -> dict:
    novel = session.get(Novel, ch.novel_id)
    return {"id": ch.id, "title": ch.title, "number": ch.number, "hidden": ch.hidden,
            "origin": ch.origin, "captured_at": ch.captured_at, "url": f"/chapter/{ch.id}",
            "novel": {"id": novel.id, "title": novel.title, "url": f"/novel/{novel.id}"}}


@app.get("/api/captures")
def api_captures(session: SessionDep, url: str):
    """The chapters already in Shelf from this page (for the extension's badge)."""
    return {"chapters": [_captured_json(session, c) for c in chapters_at(session, url)]}


class ComparePayload(BaseModel):
    url: str
    html: str


@app.post("/api/captures/compare")
async def api_compare_capture(session: SessionDep, body: ComparePayload):
    """The chapters already in Shelf from this page, each with whether the page's chapter
    text is still the same as when it was captured (`same`, None if the page has no
    chapter text now) and both lengths in characters."""
    out = []
    for ch in chapters_at(session, body.url):
        found = await run_in_threadpool(compare_page, session, ch, body.url, body.html)
        out.append(_captured_json(session, ch) | found)
    return {"chapters": out}


class ImagePayload(BaseModel):
    url: str
    data: str  # base64


class ImagesPayload(BaseModel):
    images: list[ImagePayload]


@app.post("/api/novels/{novel_id}/images")
def api_add_images(session: SessionDep, novel_id: int, body: ImagesPayload):
    """Images of chapters, sent by the browser extension after the chapter
    (see `images_wanted`)."""
    import base64
    import binascii

    novel = get_novel(session, novel_id)
    saved = 0
    for img in body.images[:200]:
        try:
            data = base64.b64decode(img.data, validate=True)
        except (binascii.Error, ValueError):
            continue
        saved += save_image(novel.id, img.url, data)
    return {"saved": saved}


IMAGE_HEADERS = {"Cache-Control": "public, max-age=86400", "X-Content-Type-Options": "nosniff",
                 "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"}


@app.get("/novel/{novel_id}/export.epub")
def export_novel(session: SessionDep, novel_id: int):
    """The novel as an EPUB e-book, as Shelf shows it."""
    from fastapi.responses import FileResponse
    from starlette.background import BackgroundTask

    from .export import export_filename, export_to_temp

    novel = get_novel(session, novel_id)
    path = export_to_temp(session, novel, trim_rules(session, novel_id))
    return FileResponse(path, media_type="application/epub+zip",
                        filename=export_filename(novel),
                        background=BackgroundTask(path.unlink, missing_ok=True))


# -- OPDS catalog ----------------------------------------------------------
#
# For e-reader apps: the library as OPDS feeds, each novel offered as its EPUB export.


def _opds_response(body: bytes, kind: str) -> Response:
    return Response(body, media_type=kind + ";charset=utf-8")


def _opds_url(request: Request):
    base = str(request.base_url).rstrip("/")
    return lambda path: base + path


def _catalog_novels(session: Session) -> tuple[list[Novel], dict[int, int]]:
    """Novels with chapters to read (an empty EPUB is no use), most recently updated first."""
    counts = shown_counts(session)
    novels = [n for n in session.exec(select(Novel)).all() if counts.get(n.id)]
    novels.sort(key=opds.novel_updated, reverse=True)
    return novels, counts


def _new_novels(session: Session, novels: list[Novel]) -> list[Novel]:
    left = chapters_left(session)
    return [n for n in novels if new_count(n, left.get(n.id, 0))]


@app.get("/opds")
def opds_root(request: Request, session: SessionDep):
    novels, _ = _catalog_novels(session)
    sections = [
        ("/opds/all", "All novels", "Every novel, by title", len(novels)),
        ("/opds/updated", "Recently updated", "Novels with chapters added lately",
         len(novels)),
        ("/opds/new", "New chapters", "Novels with chapters since you last read",
         len(_new_novels(session, novels))),
    ]
    for key, label in STATUSES.items():
        count = sum(1 for n in novels if n.reading_status == key)
        if count:
            sections.append((f"/opds/list/{key}", label, f"Your {label} list", count))
    updated = opds.novel_updated(novels[0]) if novels else None
    return _opds_response(opds.navigation(_opds_url(request), sections, updated),
                          opds.NAVIGATION)


@app.get("/opds/all")
def opds_all(request: Request, session: SessionDep, page: int = 1):
    novels, counts = _catalog_novels(session)
    novels.sort(key=lambda n: (n.title or n.archive_title).lower())
    return _opds_response(opds.acquisition(_opds_url(request), "/opds/all", "All novels",
                                           novels, counts, page), opds.ACQUISITION)


@app.get("/opds/updated")
def opds_updated(request: Request, session: SessionDep, page: int = 1):
    novels, counts = _catalog_novels(session)
    return _opds_response(opds.acquisition(_opds_url(request), "/opds/updated",
                                           "Recently updated", novels, counts, page),
                          opds.ACQUISITION)


@app.get("/opds/new")
def opds_new(request: Request, session: SessionDep, page: int = 1):
    novels, counts = _catalog_novels(session)
    return _opds_response(opds.acquisition(_opds_url(request), "/opds/new", "New chapters",
                                           _new_novels(session, novels), counts, page),
                          opds.ACQUISITION)


@app.get("/opds/list/{status}")
def opds_list(request: Request, session: SessionDep, status: str, page: int = 1):
    if status not in STATUSES:
        raise HTTPException(404)
    novels, counts = _catalog_novels(session)
    novels = [n for n in novels if n.reading_status == status]
    return _opds_response(opds.acquisition(_opds_url(request), f"/opds/list/{status}",
                                           STATUSES[status], novels, counts, page),
                          opds.ACQUISITION)


@app.get("/opds/search.xml")
def opds_search_description(request: Request):
    return _opds_response(opds.opensearch(_opds_url(request)), opds.OPENSEARCH)


@app.get("/opds/search")
def opds_search(request: Request, session: SessionDep, q: str = "", page: int = 1):
    novels, counts = _catalog_novels(session)
    novels = [n for n in novels if matches(n, q)] if q.strip() else []
    return _opds_response(opds.acquisition(_opds_url(request), "/opds/search",
                                           f"Search: {q}", novels, counts, page, query=q),
                          opds.ACQUISITION)


@app.post("/novel/{novel_id}/images/fetch")
def images_fetch(session: SessionDep, novel_id: int):
    """Download the images of the novel's chapters that Shelf has no copy of."""
    get_novel(session, novel_id)
    start_image_fetch(novel_id)
    return RedirectResponse(f"/novel/{novel_id}#images", status_code=303)


@app.get("/api/novels/{novel_id}/images/fetch")
def images_fetch_status(novel_id: int):
    s = fetch_status(novel_id)
    return asdict(s) if s else {"running": False}


@app.get("/novel/{novel_id}/image/{name}")
def chapter_image(novel_id: int, name: str):
    """An image stored with a chapter sent from the browser."""
    import mimetypes

    from fastapi.responses import FileResponse

    path = images_dir(novel_id) / name
    if not STORED_NAME_RE.match(name) or not path.is_file():
        raise HTTPException(404)
    return FileResponse(path, media_type=mimetypes.guess_type(name)[0] or "image/jpeg",
                        headers=IMAGE_HEADERS)


@app.get("/novel/{novel_id}/archive-image")
def archive_image(session: SessionDep, novel_id: int, url: str):
    """An image in the novel's WACZ archive."""
    from fastapi.responses import Response

    found = read_archived_image(get_novel(session, novel_id), url)
    if found is None:
        raise HTTPException(404)
    return Response(found[0], media_type=found[1], headers=IMAGE_HEADERS)


@app.get("/extension.zip")
def extension_zip():
    """The browser extension, zipped (load it unpacked, or install the zip in Firefox)."""
    return _extension_response("desktop")


@app.get("/extension-android.zip")
def extension_android_zip():
    """The extension for Firefox on Android (see extensions.py)."""
    return _extension_response("android")


@app.get("/extension.xpi")
def extension_xpi():
    """The extension signed for Firefox, in builds that have it (a release's)."""
    return _signed_response("desktop")


@app.get("/extension-android.xpi")
def extension_android_xpi():
    return _signed_response("android")


def _signed_response(kind: str):
    from fastapi.responses import FileResponse

    from . import extensions

    path = extensions.signed(kind)
    if path is None:
        raise HTTPException(404, "This build of Shelf doesn't have the signed add-on")
    return FileResponse(path, media_type="application/x-xpinstall", filename=path.name)


def _extension_response(kind: str):
    from fastapi.responses import Response

    from . import extensions

    name = extensions.NAMES[kind]
    return Response(extensions.zip_bytes(kind), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{name}.zip"'})
