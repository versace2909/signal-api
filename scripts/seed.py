#!/usr/bin/env python3
"""Seed script for Car Rental Dynamic Pricing platform.

Usage:
    python scripts/seed.py           # seed data if not exists
    python scripts/seed.py --reset   # drop all data and re-seed
"""

import asyncio
import sys
import uuid
from pathlib import Path

# Allow running from project root
sys.path.insert(0, str(Path(__file__).parent.parent))

from passlib.context import CryptContext
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings
from app.models.booking import Booking
from app.models.car import Car, CarBrand, CarType
from app.models.supplier import CarSupplier, SupplierLocation
from app.models.user import User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


SUPPLIERS = [
    {
        "name": "Hertz Australia",
        "business_number": "28 008 426 208",
        "locations": [
            {"city": "Sydney", "country": "AU", "address": "Terminal 1, Sydney Airport, Mascot NSW 2020"},
            {"city": "Melbourne", "country": "AU", "address": "Melbourne Airport, Tullamarine VIC 3045"},
            {"city": "Brisbane", "country": "AU", "address": "Brisbane Airport, Eagle Farm QLD 4009"},
        ],
    },
    {
        "name": "Avis New Zealand",
        "business_number": "53-012-345",
        "locations": [
            {"city": "Auckland", "country": "NZ", "address": "Ray Emery Drive, Auckland Airport, Mangere 2022"},
            {"city": "Wellington", "country": "NZ", "address": "Stewart Duff Drive, Wellington Airport, Rongotai 6022"},
            {"city": "Christchurch", "country": "NZ", "address": "Durey Road, Christchurch Airport, Harewood 8053"},
        ],
    },
    {
        "name": "Budget Car Rental",
        "business_number": "36 004 796 112",
        "locations": [
            {"city": "Perth", "country": "AU", "address": "Perth Airport Terminal 1, Redcliffe WA 6104"},
            {"city": "Adelaide", "country": "AU", "address": "Airport Road, Adelaide Airport SA 5950"},
            {"city": "Sydney", "country": "AU", "address": "75 King Street, Sydney NSW 2000"},
        ],
    },
    {
        "name": "Europcar Oceania",
        "business_number": "44 123 456 789",
        "locations": [
            {"city": "Melbourne", "country": "AU", "address": "247 La Trobe Street, Melbourne VIC 3000"},
            {"city": "Auckland", "country": "NZ", "address": "29 Customs Street West, Auckland CBD 1010"},
            {"city": "Brisbane", "country": "AU", "address": "484 Adelaide Street, Brisbane City QLD 4000"},
        ],
    },
    {
        "name": "Thrifty Car & Truck Rental",
        "business_number": "61 098 765 432",
        "locations": [
            {"city": "Cairns", "country": "AU", "address": "Cairns Airport, Airport Avenue, Cairns QLD 4870"},
            {"city": "Gold Coast", "country": "AU", "address": "Gold Coast Airport, Eastern Avenue, Bilinga QLD 4225"},
            {"city": "Wellington", "country": "NZ", "address": "Corner Tory & Courtenay Place, Wellington 6011"},
        ],
    },
]

BRANDS = ["Toyota", "Honda", "Mazda", "Ford", "Hyundai", "Volkswagen", "BMW", "Kia", "Nissan", "Mitsubishi"]

CAR_TYPES = [
    {"name": "Sedan", "fuel_type": "petrol"},
    {"name": "Sedan", "fuel_type": "hybrid"},
    {"name": "SUV", "fuel_type": "petrol"},
    {"name": "SUV", "fuel_type": "hybrid"},
    {"name": "SUV", "fuel_type": "electric"},
    {"name": "Hatchback", "fuel_type": "petrol"},
    {"name": "Hatchback", "fuel_type": "hybrid"},
    {"name": "Van", "fuel_type": "diesel"},
    {"name": "Van", "fuel_type": "petrol"},
]

CARS_TEMPLATE = [
    # (brand, model, year, car_type_name, fuel_type, plate_suffix)
    ("Toyota", "Camry", 2023, "Sedan", "petrol", "001"),
    ("Toyota", "Camry Hybrid", 2024, "Sedan", "hybrid", "002"),
    ("Toyota", "RAV4", 2023, "SUV", "petrol", "003"),
    ("Toyota", "RAV4 Hybrid", 2024, "SUV", "hybrid", "004"),
    ("Honda", "Civic", 2023, "Hatchback", "petrol", "005"),
    ("Honda", "CR-V", 2023, "SUV", "petrol", "006"),
    ("Mazda", "Mazda3", 2024, "Hatchback", "petrol", "007"),
    ("Mazda", "CX-5", 2023, "SUV", "petrol", "008"),
    ("Ford", "Transit", 2022, "Van", "diesel", "009"),
    ("Hyundai", "Tucson", 2024, "SUV", "hybrid", "010"),
    ("Hyundai", "i30", 2023, "Hatchback", "hybrid", "011"),
    ("Volkswagen", "Golf", 2023, "Hatchback", "petrol", "012"),
    ("BMW", "X3", 2024, "SUV", "electric", "013"),
    ("Kia", "Sportage", 2023, "SUV", "petrol", "014"),
    ("Nissan", "Leaf", 2024, "Hatchback", "petrol", "015"),
    ("Mitsubishi", "Outlander", 2023, "SUV", "hybrid", "016"),
    ("Toyota", "HiAce", 2022, "Van", "diesel", "017"),
    ("Ford", "Escape", 2023, "SUV", "hybrid", "018"),
]

ADMIN_USER = {
    "email": "admin@carrental.com",
    "password": "Admin@2026!",
    "full_name": "Platform Administrator",
}

DEMO_USERS = [
    {"email": "alice@example.com", "password": "Alice@2026!", "full_name": "Alice Johnson"},
    {"email": "bob@example.com", "password": "Bob@2026!", "full_name": "Bob Williams"},
]


async def reset_all(session: AsyncSession) -> None:
    print("Resetting all data...")
    for table in [Booking, Car, SupplierLocation, CarSupplier, CarBrand, CarType, User]:
        await session.execute(delete(table))
    await session.commit()
    print("All data cleared.")


async def seed(session: AsyncSession) -> None:
    # --- Admin user ---
    result = await session.execute(select(User).where(User.email == ADMIN_USER["email"]))
    admin = result.scalar_one_or_none()
    if admin is None:
        admin = User(
            email=ADMIN_USER["email"],
            password_hash=pwd_context.hash(ADMIN_USER["password"]),
            full_name=ADMIN_USER["full_name"],
            is_admin=True,
        )
        session.add(admin)
        await session.flush()
        print(f"Created admin user: {admin.email}")
    else:
        print(f"Admin user already exists: {admin.email}")

    # --- Demo users ---
    for ud in DEMO_USERS:
        result = await session.execute(select(User).where(User.email == ud["email"]))
        user = result.scalar_one_or_none()
        if user is None:
            user = User(
                email=ud["email"],
                password_hash=pwd_context.hash(ud["password"]),
                full_name=ud["full_name"],
                is_admin=False,
            )
            session.add(user)
            await session.flush()
            print(f"Created user: {user.email}")

    # --- Car brands ---
    brand_map: dict[str, CarBrand] = {}
    for brand_name in BRANDS:
        result = await session.execute(select(CarBrand).where(CarBrand.name == brand_name))
        brand = result.scalar_one_or_none()
        if brand is None:
            brand = CarBrand(name=brand_name)
            session.add(brand)
            await session.flush()
            print(f"Created brand: {brand_name}")
        brand_map[brand_name] = brand

    # --- Car types ---
    type_map: dict[tuple[str, str], CarType] = {}
    for ct in CAR_TYPES:
        result = await session.execute(
            select(CarType).where(CarType.name == ct["name"], CarType.fuel_type == ct["fuel_type"])
        )
        car_type = result.scalar_one_or_none()
        if car_type is None:
            car_type = CarType(name=ct["name"], fuel_type=ct["fuel_type"])
            session.add(car_type)
            await session.flush()
            print(f"Created car type: {ct['name']} ({ct['fuel_type']})")
        type_map[(ct["name"], ct["fuel_type"])] = car_type

    # --- Suppliers and locations ---
    supplier_location_map: dict[str, list[SupplierLocation]] = {}
    for sd in SUPPLIERS:
        result = await session.execute(select(CarSupplier).where(CarSupplier.name == sd["name"]))
        supplier = result.scalar_one_or_none()
        if supplier is None:
            supplier = CarSupplier(name=sd["name"], business_number=sd["business_number"])
            session.add(supplier)
            await session.flush()
            print(f"Created supplier: {supplier.name}")

        locations: list[SupplierLocation] = []
        for loc_data in sd["locations"]:
            result = await session.execute(
                select(SupplierLocation).where(
                    SupplierLocation.supplier_id == supplier.id,
                    SupplierLocation.city == loc_data["city"],
                )
            )
            loc = result.scalar_one_or_none()
            if loc is None:
                loc = SupplierLocation(
                    supplier_id=supplier.id,
                    city=loc_data["city"],
                    country=loc_data["country"],
                    address=loc_data["address"],
                )
                session.add(loc)
                await session.flush()
                print(f"  Created location: {loc_data['city']}, {loc_data['country']}")
            locations.append(loc)

        supplier_location_map[sd["name"]] = locations

    # --- Cars: assign across suppliers ---
    all_suppliers = list(supplier_location_map.keys())
    for idx, (brand_name, model, year, type_name, fuel_type, suffix) in enumerate(CARS_TEMPLATE):
        # Distribute cars across suppliers
        supplier_name = all_suppliers[idx % len(all_suppliers)]
        locations = supplier_location_map[supplier_name]
        home_location = locations[idx % len(locations)]

        result = await session.execute(select(CarSupplier).where(CarSupplier.name == supplier_name))
        supplier = result.scalar_one_or_none()

        plate = f"CAR-{suffix}-{idx + 1:03d}"
        result = await session.execute(select(Car).where(Car.plate_number == plate))
        car = result.scalar_one_or_none()
        if car is None:
            brand = brand_map.get(brand_name)
            car_type = type_map.get((type_name, fuel_type))
            if brand is None or car_type is None:
                continue
            car = Car(
                supplier_id=supplier.id,
                brand_id=brand.id,
                car_type_id=car_type.id,
                model=model,
                year=year,
                plate_number=plate,
                status="active",
                home_location_id=home_location.id,
            )
            session.add(car)
            await session.flush()
            print(f"  Created car: {year} {brand_name} {model} [{plate}] at {home_location.city}")

    await session.commit()
    print("\nSeeding complete!")


async def main() -> None:
    reset = "--reset" in sys.argv

    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session = async_sessionmaker(engine, expire_on_commit=False)

    async with async_session() as session:
        if reset:
            await reset_all(session)
        await seed(session)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
