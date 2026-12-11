from sqlalchemy import select
from sqlalchemy.orm import Session

from claimdesk.api.security import hash_password
from claimdesk.db import models as db
from claimdesk.people import DEPARTMENTS, PEOPLE, email_of, first_name


def seed_demo(session: Session, password: str) -> None:
    # only the first time, when there are no departments yet
    if session.scalar(select(db.Department.id).limit(1)):
        return

    departments = {}
    for name, budget in DEPARTMENTS.items():
        departments[name] = db.Department(name=name, monthly_budget=budget)
        session.add(departments[name])
    session.flush()

    password_hash = hash_password(password)
    ids = {}
    for name, department, role, manager in PEOPLE:
        employee = db.Employee(
            department_id=departments[department].id,
            manager_id=ids[manager] if manager else None,
            name=name,
            email=email_of(name),
            role=role.value,
        )
        session.add(employee)
        session.flush()
        ids[first_name(name)] = employee.id
        session.add(
            db.User(employee_id=employee.id, email=email_of(name), password_hash=password_hash)
        )
