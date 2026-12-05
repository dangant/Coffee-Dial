from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.brew import Brew
from app.models.lookups import BrewDevice, BrewMethod, FlavorNote, Grinder

# What a new brew or template starts with in the Grinder field. A template or a
# copied-over brew that names another grinder still wins; this only fills a blank.
DEFAULT_GRINDER = "1Zpresso J-Max"

# Each device implies exactly one method. These cover the seeded devices before
# anything has been brewed on them; after that, brew history decides.
_DEVICE_METHOD_DEFAULTS = {
    "Flair Espresso": "Espresso",
    "Chemex": "Pour Over",
    "V60 01": "Pour Over",
    "V60 02": "Pour Over",
    "Kalita Wave 185": "Pour Over",
}


def device_methods(db: Session) -> dict[str, str]:
    """Device name -> the brew method that goes with it.

    Picking a device on the brew form sets the method from this, so the two fields
    are filled once. A device's own history wins over the seeded default, taking the
    method it has been logged with most; a device added inline learns its method
    from the first brew saved with it.
    """
    mapping = dict(_DEVICE_METHOD_DEFAULTS)
    rows = (
        db.query(Brew.brew_device, Brew.brew_method, func.count(Brew.id))
        .filter(Brew.brew_device.isnot(None), Brew.brew_device != "",
                Brew.brew_method.isnot(None), Brew.brew_method != "")
        .group_by(Brew.brew_device, Brew.brew_method)
        .all()
    )
    best: dict[str, tuple[int, str]] = {}
    # Sorted so a tie lands on the same method every time.
    for device, method, count in sorted(rows, key=lambda r: (r[0], -r[2], r[1])):
        if device not in best:
            best[device] = (count, method)
    mapping.update({device: method for device, (_, method) in best.items()})
    return mapping


def list_flavor_notes(db: Session) -> list[FlavorNote]:
    return db.query(FlavorNote).order_by(FlavorNote.name).all()


def add_flavor_note(db: Session, name: str) -> FlavorNote:
    existing = db.query(FlavorNote).filter(FlavorNote.name == name).first()
    if existing:
        return existing
    note = FlavorNote(name=name)
    db.add(note)
    db.commit()
    db.refresh(note)
    return note


def list_brew_devices(db: Session) -> list[BrewDevice]:
    return db.query(BrewDevice).order_by(BrewDevice.name).all()


def add_brew_device(db: Session, name: str) -> BrewDevice:
    existing = db.query(BrewDevice).filter(BrewDevice.name == name).first()
    if existing:
        return existing
    device = BrewDevice(name=name)
    db.add(device)
    db.commit()
    db.refresh(device)
    return device


def list_grinders(db: Session) -> list[Grinder]:
    return db.query(Grinder).order_by(Grinder.name).all()


def add_grinder(db: Session, name: str) -> Grinder:
    existing = db.query(Grinder).filter(Grinder.name == name).first()
    if existing:
        return existing
    grinder = Grinder(name=name)
    db.add(grinder)
    db.commit()
    db.refresh(grinder)
    return grinder


def list_brew_methods(db: Session) -> list[BrewMethod]:
    return db.query(BrewMethod).order_by(BrewMethod.name).all()


def add_brew_method(db: Session, name: str) -> BrewMethod:
    existing = db.query(BrewMethod).filter(BrewMethod.name == name).first()
    if existing:
        return existing
    method = BrewMethod(name=name)
    db.add(method)
    db.commit()
    db.refresh(method)
    return method


def seed_lookups(db: Session) -> None:
    """Seed default flavor notes and brew devices if none exist."""
    if db.query(FlavorNote).count() == 0:
        defaults = [
            "Berry", "Blackberry", "Blueberry", "Caramel", "Cherry",
            "Chocolate", "Cinnamon", "Citrus", "Cocoa", "Coconut",
            "Cranberry", "Floral", "Grape", "Green Apple", "Hazelnut",
            "Honey", "Jasmine", "Lemon", "Mango", "Maple",
            "Molasses", "Nougat", "Nutty", "Orange", "Peach",
            "Peanut", "Plum", "Raspberry", "Stone Fruit", "Strawberry",
            "Sugarcane", "Toffee", "Tropical", "Vanilla", "Winey",
        ]
        for name in defaults:
            db.add(FlavorNote(name=name))
        db.commit()

    if db.query(Grinder).count() == 0:
        defaults = [
            "1Zpresso J-Max", "1Zpresso JX-Pro", "1Zpresso K-Max", "1Zpresso K-Plus",
            "1Zpresso Q2", "Baratza Encore", "Baratza Sette 270",
            "Baratza Virtuoso+", "Comandante C40", "Fellow Ode",
            "Hario Skerton", "JavaPresse Manual", "Kinu M47",
            "Niche Zero", "Porlex Mini", "Timemore C2",
            "Timemore Chestnut X",
        ]
        for name in defaults:
            db.add(Grinder(name=name))
        db.commit()

    if db.query(BrewDevice).count() == 0:
        defaults = [
            "Flair Espresso", "Chemex", "V60 01", "V60 02", "Kalita Wave 185",
        ]
        for name in defaults:
            db.add(BrewDevice(name=name))
        db.commit()

    if db.query(BrewMethod).count() == 0:
        defaults = ["Pour Over", "Espresso"]
        for name in defaults:
            db.add(BrewMethod(name=name))
        db.commit()
