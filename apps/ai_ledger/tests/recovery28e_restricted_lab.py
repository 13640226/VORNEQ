"""Restricted-role integration adapter, synthetic disposable PostgreSQL only.

The coordinator trusts two separate financial writers, not the application role.
The admission issuer cannot modify financial tables. This is not a proof against
compromise of a financial writer: narrow DML remains directly granted to it.
"""
import ipaddress
from datetime import datetime, timezone

from apps.ai_ledger.durable_transfer import require
from apps.ai_ledger.tests import recovery28c_transfer_lab as transfer
from apps.ai_ledger.tests import recovery28d_rollback_lab as rollback

SOURCE_DB, DEST_DB = transfer.SOURCE_DB, transfer.DEST_DB


class RestrictedBackend:
    SOURCE_DB, DEST_DB = SOURCE_DB, DEST_DB
    source_markers = staticmethod(transfer.source_markers)
    intent_row = staticmethod(transfer.intent_row)
    verify_intent = staticmethod(transfer.verify_intent)
    digest = staticmethod(transfer.digest)
    prepare_intent = staticmethod(transfer.prepare_intent)
    copy_or_verify = staticmethod(transfer.copy_or_verify)
    mark_completed = staticmethod(transfer.mark_completed)
    book_rollback = staticmethod(rollback.book_rollback)

    def __init__(self, roles, schema, ids, grant, operation):
        self.roles, self.schema, self.ids = roles, schema, ids
        self.grant, self.operation = grant, operation

    def identity(self, conn, expected):
        row = transfer.query(conn, "SELECT current_database(),session_user,current_user,"
                             "host(inet_server_addr()),current_setting('server_version_num'),"
                             "current_setting('fsync'),current_setting('synchronous_commit'),"
                             "pg_is_in_recovery(),(SELECT oid::text FROM pg_database "
                             "WHERE datname=current_database()),"
                             "(SELECT system_identifier::text FROM pg_control_system())")[0]
        db, session, role, address, version, fsync, sync, replica, oid, cluster = row
        wanted = self.roles["source" if expected == SOURCE_DB else "destination"]
        require((db, session, role) == (expected, wanted, wanted), "RESTRICTED_IDENTITY")
        ip = ipaddress.ip_address(address)
        require(ip.is_private and not ip.is_loopback and int(version)//10000 in (16,18),
                "RESTRICTED_NETWORK")
        require((fsync, sync, replica) == ("on", "on", False), "RESTRICTED_DURABILITY")
        flags = transfer.query(conn, "SELECT rolsuper,rolcreaterole,rolcreatedb,rolreplication,"
                               "rolbypassrls FROM pg_roles WHERE rolname=current_user")[0]
        require(not any(flags), "RESTRICTED_ROLE_FLAGS")
        actual = {"database": db, "oid": oid, "cluster": cluster}
        require(actual == self.ids["source" if expected == SOURCE_DB else "destination"],
                "RESTRICTED_DATABASE_BINDING")
        return actual

    def admission(self, src, request, ids):
        rows = transfer.query(src, f"SELECT operation,request,databases,expires_at,source_role,"
                              f"destination_role FROM {self.schema}.admission WHERE grant_id=%s",
                              [self.grant])
        require(len(rows) == 1, "AUTHORITY_GRANT_MISSING")
        operation, bound, databases, expires, source_role, destination_role = rows[0]
        require(operation == self.operation and bound == request and databases == ids
                and (source_role,destination_role) == (self.roles["source"],self.roles["destination"]),
                "AUTHORITY_GRANT_BINDING")
        require(expires > datetime.now(timezone.utc), "AUTHORITY_GRANT_EXPIRED")

    def lock_source(self, src):
        transfer.query(src, f"SELECT {self.schema}.lock_scope()")

    def lock_destination(self, dst):
        transfer.query(dst, f"SELECT {self.schema}.lock_scope()")

    lock_local = lock_destination

    def source_snapshot(self, src, request, ids):
        self.lock_source(src)
        self.admission(src, request, ids)
        return transfer.source_snapshot(src, request, ids)

    def inspect_rollback(self, src, dst, request, ids):
        self.admission(src, request, ids)
        return rollback.inspect_rollback(src, dst, request, ids)
