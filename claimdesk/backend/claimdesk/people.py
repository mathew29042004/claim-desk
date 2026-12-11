# demo company, used by the demo, the tests and the database seed

from decimal import Decimal

from claimdesk.domain.models import Employee, Role

# monthly budget of each department
DEPARTMENTS = {
    "Management": Decimal("100000.00"),
    "Engineering": Decimal("200000.00"),
    "Sales": Decimal("150000.00"),
    "Finance": Decimal("50000.00"),
}

# name, department, role, manager (first name)
PEOPLE = [
    ("Suresh Nair", "Management", Role.MANAGER, None),
    ("Arjun Rao", "Engineering", Role.MANAGER, "Suresh"),
    ("Meena Pillai", "Sales", Role.MANAGER, "Suresh"),
    ("Lakshmi Iyer", "Finance", Role.FINANCE, "Suresh"),
    ("Farhan Ali", "Finance", Role.FINANCE, "Suresh"),
    ("Divya Sharma", "Engineering", Role.EMPLOYEE, "Arjun"),
    ("Karthik Raja", "Engineering", Role.EMPLOYEE, "Arjun"),
    ("Priya Menon", "Sales", Role.EMPLOYEE, "Meena"),
]


def first_name(name: str) -> str:
    return name.split()[0]


def email_of(name: str) -> str:
    return f"{first_name(name).lower()}@example.com"


def demo_employees() -> list[Employee]:
    # ids follow the order of PEOPLE, starting at 1
    ids = {}
    for number, (name, _, _, _) in enumerate(PEOPLE, start=1):
        ids[first_name(name)] = number
    employees = []
    for name, department, role, manager in PEOPLE:
        employees.append(
            Employee(
                id=ids[first_name(name)],
                name=name,
                email=email_of(name),
                department=department,
                role=role,
                manager_id=ids[manager] if manager else None,
            )
        )
    return employees
