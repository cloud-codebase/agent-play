# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from __future__ import annotations

import asyncio
import contextvars
import logging

from cloudtracelog import (
    ContextFilter,
    bind_context,
    clear_context,
    get_context,
    log_context,
    register_context_var,
    session_id_var,
    set_session_id,
    unbind_context,
    unregister_context_var,
)


def setup_function() -> None:
    clear_context()


def teardown_function() -> None:
    clear_context()


def test_session_id_var_and_helper() -> None:
    assert session_id_var.get() is None
    set_session_id("sess-001")
    assert session_id_var.get() == "sess-001"
    assert get_context() == {"session_id": "sess-001"}


def test_bind_and_unbind_context() -> None:
    bind_context(session_id="sess-100", tenant_id="acme", attempt=2)
    assert session_id_var.get() == "sess-100"
    assert get_context() == {"session_id": "sess-100", "tenant_id": "acme", "attempt": 2}

    unbind_context("tenant_id")
    assert get_context() == {"session_id": "sess-100", "attempt": 2}

    bind_context(attempt=None)
    assert get_context() == {"session_id": "sess-100"}


def test_log_context_restores_previous_values() -> None:
    bind_context(session_id="outer-sess", env="prod")
    with log_context(session_id="inner-sess", tool="query_logs"):
        assert session_id_var.get() == "inner-sess"
        assert get_context() == {
            "session_id": "inner-sess",
            "env": "prod",
            "tool": "query_logs",
        }

    assert session_id_var.get() == "outer-sess"
    assert get_context() == {"session_id": "outer-sess", "env": "prod"}


def test_async_task_isolation_copy_on_write() -> None:
    async def run() -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
        bind_context(request_id="req-root")

        async def worker_a() -> dict[str, object]:
            await asyncio.sleep(0.01)
            bind_context(worker="A", session_id="sess-A")
            await asyncio.sleep(0.01)
            return get_context()

        async def worker_b() -> dict[str, object]:
            async with log_context(worker="B", session_id="sess-B"):
                await asyncio.sleep(0.015)
                return get_context()

        ctx_a, ctx_b = await asyncio.gather(worker_a(), worker_b())
        return get_context(), ctx_a, ctx_b

    root_ctx, ctx_a, ctx_b = asyncio.run(run())
    assert root_ctx == {"request_id": "req-root"}
    assert ctx_a == {"request_id": "req-root", "worker": "A", "session_id": "sess-A"}
    assert ctx_b == {"request_id": "req-root", "worker": "B", "session_id": "sess-B"}


def test_register_custom_context_var() -> None:
    custom_var: contextvars.ContextVar[str | None] = contextvars.ContextVar(
        "custom_corr_id", default=None
    )
    register_context_var("correlation_id", custom_var)
    try:
        custom_var.set("corr-777")
        assert get_context()["correlation_id"] == "corr-777"
    finally:
        unregister_context_var("correlation_id")


def test_context_filter_respects_explicit_record_extra() -> None:
    bind_context(session_id="ambient-session", region="europe-west1")
    flt = ContextFilter(static_fields={"service": "orders-api"})
    record = logging.LogRecord(
        name="orders",
        level=logging.INFO,
        pathname="/app/main.py",
        lineno=12,
        msg="Order created",
        args=(),
        exc_info=None,
    )
    record.session_id = "explicit-override"

    assert flt.filter(record) is True
    assert record.session_id == "explicit-override"
    assert getattr(record, "region") == "europe-west1"  # noqa: B009
    assert getattr(record, "service") == "orders-api"  # noqa: B009
