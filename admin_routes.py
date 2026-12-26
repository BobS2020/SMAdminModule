import secrets
import hmac
from fastapi import APIRouter, Request, Form, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from auth import ensure_token
from db import (
    get_changelog_entries,
    get_changelog_by_id,
    update_user_deletion_mysql,
    get_dashboard_counts,
)
import os
from dotenv import load_dotenv
load_dotenv()
from utils.code_table_loader import get_code_message

BASE_URL = os.getenv("BASE_URL", "http://localhost:8001")

templates = Jinja2Templates(directory="templates")

router = APIRouter()

print("TEMPLATES TYPE:", type(templates))

# Screen0 – Admin Gate
@router.get("/admin")
async def admin_home(request: Request):
    result = await ensure_token(request)
    if result:
        return result
    return RedirectResponse(f"{BASE_URL}/admin/screen1")


# Screen1 – Search Hub
# Screen1 - Administrative Dashboard
@router.get("/admin/screen1")
async def screen1(request: Request):

    result = await ensure_token(request)
    if result:
        return result

    counts = get_dashboard_counts()

    return templates.TemplateResponse(
        request,
        "screen1.html",
        {
            "request": request,
            "counts": counts,
            "title_text": "Administrative Dashboard",
            "subtitle_text": "Student Changes and Pending Administrative Actions",
        }
    )


# Screen2 - Search Results
@router.get("/admin/screen2")
async def screen2(
    request: Request,
    mode: str | None = None,
    name: str | None = None,
    qtr: str | None = None,
    student_no: str | None = None,
    requested_by: str | None = None,
    dashboard_filter: str | None = None,
):

    result = await ensure_token(request)
    if result:
        return result

    results = get_changelog_entries(
        mode=mode,
        name=name,
        qtr=qtr,
        student_no=student_no,
        requested_by=requested_by,
        dashboard_filter=dashboard_filter,
    )

    return templates.TemplateResponse(
        request,
        "screen2.html",
        {
            "request": request,
            "results": results,
        }
    )


# Screen3 – Review + Confirm Deletion
@router.get("/admin/screen3")
async def screen3(request: Request, logid: int):

    # Save original URL BEFORE ensure_token()
    original_url = str(request.url)

    # Ask ensure_token if user is authenticated
    result = await ensure_token(request)

    if result:
        # User is NOT authenticated → redirect to MSAL
        response = RedirectResponse(url="/auth/start")
        response.set_cookie("post_auth_redirect", original_url)
        return response

    record = get_changelog_by_id(logid)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Change record not found"
        )

    # Generate a token for this administrative confirmation.
    csrf_token = secrets.token_urlsafe(32)

    request.session["csrf_token"] = csrf_token

    # Build administrative warnings from the original
    # Student Manager processing status codes.
    admin_warnings = []

    if record.get("ArchiveCode") == 2:
        admin_warnings.append({
            "title": "Grade Archiving Failed",
            "message": (
                "Student Manager reported an error while archiving "
                "academic records."
            ),
            "action": (
                "Pull the student's transcript to verify the grades exist in OBA_Archive. "
                "If missing, research the student's score in C365 to identify what should be archived. "
                "Use Add Archive Record or Change a Student's Score in Organizer to correct the record."
                "There must be a correct record in the archve archive before deleting the old enrollment."
            )
        })

    if record.get("EnrollCode") == 2:
        admin_warnings.append({
            "title": "Enrollment Change Failed",
            "message": (
                "Student Manager could not complete the enrollment change."
            ),
            "action": (
                "Check the student's current enrollments in Classe365. "
                "Add the enrollment manually in C365 or contact a super administrator. "
                "Verify the new enrollment before deleting the old one."
            )
        })

    if record.get("ProgramCode") == 2:
        admin_warnings.append({
            "title": "Program Change Failed",
            "message": (
                "Student Manager reported an error changing "
                "the student's program."
            ),
            "action": (
                "Check the student's program assignment in Classe365. "
                "Correct it manually or contact a super administrator before "
                "confirming completion."
            )
        })

    if record.get("WorkshopCode") == 2:
        admin_warnings.append({
            "title": "Workshop Enrollment Requires Review",
            "message": (
                "Student Manager found workshop enrollment associated "
                "with the student's old cohort."
            ),
            "action": (
                "Review the student's current workshop enrollments in Classe365. "
                "Deleting the old enrollment will remove the workshop enrollment. "
                "Re-enroll the student in the workshop after deleting the old cohort enrollment. "
                
            )
        })

    if record.get("WorkshopCode") == 3:
        admin_warnings.append({
            "title": "Incomplete Workshops",
            "message": (
                "Student Manager identified incomplete workshops."
            ),
            "action": (
                "The student needs to complete the workshop before deleting the enrollment. "
                "Pull a transcript and confirm that the workshop score is recorded "
                "before deleting the old cohort enrollment."
            )
        })

    if record.get("DeleteCode") == 3:
             admin_warnings.append({
                 "title": "Incomplete Quarter Scores",
                 "message": (
                     "Student Manager found incomplete scores for the course."
                 ),
                 "action": (
                     "Wait until the quarter has been closed out and the archive updated "
                     "before deleting the old cohort enrollment. "
                     "Pull a transcript and confirm that the score is recorded "
                     "before confirming deletion of this enrollment. "
                     
                 )
             })   



    username = request.session.get("user_name")
    email = request.session.get("user_id")

    code_table = request.app.state.code_table

    delete_msg = get_code_message(code_table, "Delete", record["DeleteCode"])
    program_msg = get_code_message(code_table, "Program", record["ProgramCode"])
    workshop_msg = get_code_message(code_table, "Workshop", record["WorkshopCode"])
    enroll_msg = get_code_message(code_table, "Enrollment", record["EnrollCode"])
    archive_msg = get_code_message(code_table, "Archive", record["ArchiveCode"])

    print("Delete Code ", record["DeleteCode"])
    print("Delete Msg: ", delete_msg )
    print("Workshop Code ", record["WorkshopCode"])
    print("WORKSHOP Msg ", workshop_msg )
    print("Enroll Code: ", record["EnrollCode"])
    print("Enroll Msg: ", enroll_msg)
    print("User name: ", username)
    title_text = "Review Changes"
    subtitle_text = "If advised, delete old enrollment in C365 and select Confirm"


    return templates.TemplateResponse(
        request,
        "screen3.html",
        {
            "request": request,
            "record": record,
            "admin_warnings": admin_warnings,
            "username": username,
            "email": email,
            "delete_msg": delete_msg,
            "program_msg": program_msg,
            "workshop_msg": workshop_msg,
            "enroll_msg": enroll_msg,
            "archive_msg" : archive_msg,
            "title_text" : title_text,
            "subtitle_text" : subtitle_text,
            "csrf_token": csrf_token,
        }
    )


from fastapi import Form

from fastapi import Form, HTTPException

@router.post("/admin/delete")
async def confirm_deletion(
    request: Request,
    logid: int = Form(...),
    csrf_token: str = Form(...)
):

    result = await ensure_token(request)
    if result:
        return result

    # Validate the form's CSRF token.
    expected_token = request.session.get("csrf_token")

    if (
        not expected_token
        or not hmac.compare_digest(csrf_token, expected_token)
    ):
        raise HTTPException(
            status_code=403,
            detail="Invalid confirmation request"
        )
    
    record = get_changelog_by_id(logid)

    if not record:
        raise HTTPException(
            status_code=404,
            detail="Change record not found"
        )

    if not record["CohortToDelete"] or record["DeleteDone"]:
        raise HTTPException(
            status_code=409,
            detail="No outstanding deletion for this record"
        )

    username = request.session.get("user_name")

    updated = update_user_deletion_mysql(logid, username)

    if not updated:
        raise HTTPException(
            status_code=409,
            detail="Deletion confirmation could not be recorded"
        )

    return RedirectResponse(
        url="/admin/screen1",
        status_code=303
    )

@router.get("/admin/screen4")
async def screen4(request: Request):
    # Ensure user is authenticated
    result = await ensure_token(request)
    if result:
        return result

    username = request.cookies.get("user_name")

    return templates.TemplateResponse(
        request,
        "screen4.html",
        {
            "request": request,
            "username": username
        }
    )