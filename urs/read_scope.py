"""Reuse verified report bytes only within a request, until SQLite changes.

A separate autocommit observer tracks PRAGMA data_version across connections.
Pending writes on the reading connection also change the key; writes made through
Workflow clear results even on rollback. No cache survives the request or thread.
"""
from contextvars import ContextVar
from contextlib import contextmanager
from functools import wraps
from pathlib import Path
import sqlite3

_current=ContextVar('urs_verified_read_scope',default=None)

@contextmanager
def scope():
    if _current.get() is not None:
        yield
        return
    state={'reports':{},'observers':{}};token=_current.set(state)
    try:yield
    finally:
        for observer in state['observers'].values():observer.close()
        _current.reset(token)

def scoped(fn):
    @wraps(fn)
    def call(*args,**kwargs):
        with scope():return fn(*args,**kwargs)
    return call

def cache():
    state=_current.get()
    return state['reports'] if state is not None else None

def key(db,document,revision):
    state=_current.get()
    if state is None:return None
    path=db.execute('PRAGMA database_list').fetchone()[2]
    if not path:return None  # An unrelated :memory: database must never alias.
    if path not in state['observers']:
        state['observers'][path]=sqlite3.connect(Path(path).as_uri()+'?mode=ro',uri=True,isolation_level=None)
    version=state['observers'][path].execute('PRAGMA data_version').fetchone()[0]
    return path,version,document,revision,db.total_changes,id(db) if db.total_changes else 0

def invalidate():
    if _current.get() is not None:_current.get()['reports'].clear()
