"""Customer name correction on one saved bill (WP04-B3, FR-MST-12)."""

from sqlalchemy.orm import Session

from pharmacy.db.models.billing import Bill
from pharmacy.db.models.security import User
from pharmacy.db.unit_of_work import unit_of_work
from pharmacy.services.billing import bills
from pharmacy.services.masters._common import clean_text
from pharmacy.services.security import activity


def rename_customer_on_bill(
    session: Session, user: User, bill_id: int, new_name: str
) -> Bill:
    """Correct the printed name using billing's edit restrictions and audit.

    The customer link, master record, bill lines, amounts and stock are kept.
    Cancelled bills and credit bills with money received cannot be edited,
    as with edit_bill(). Cash bills follow billing's existing cash exception.
    """
    with unit_of_work(session):
        name = clean_text(new_name, "customer name", 50, required=True)
        bill = bills._changeable(session, bill_id)
        bills._copy_to_audit(session, user, bill)
        bill.customer_name = name
        activity.log(
            session,
            user,
            "customer_change",
            "Rename customer on bill",
            f"bill {bill.financial_year}/{bill.number}: {name}",
        )
    return bill
