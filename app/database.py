from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

database_url = settings.database_url
# Some hosts (Railway, Heroku) hand out "postgres://"; SQLAlchemy needs "postgresql://".
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql://", 1)

connect_args = {}
engine_kwargs = {}
if database_url.startswith("sqlite"):
    connect_args["check_same_thread"] = False
else:
    # Railway's proxy drops a Postgres connection that has sat idle for a few
    # minutes. Without these, the first request after a pause checks a dead
    # connection out of the pool and 500s — load a page, wait, click, error.
    #
    # pool_pre_ping is the actual fix: SQLAlchemy probes the connection before
    # handing it over and transparently reconnects if it has gone away. The
    # other two reduce how often that probe has to do any work — keepalives
    # stop the proxy calling the connection idle in the first place, and
    # pool_recycle retires connections before they reach the timeout.
    engine_kwargs["pool_pre_ping"] = True
    engine_kwargs["pool_recycle"] = 180
    connect_args.update(
        keepalives=1,
        keepalives_idle=30,
        keepalives_interval=10,
        keepalives_count=5,
    )

engine = create_engine(database_url, connect_args=connect_args, **engine_kwargs)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
