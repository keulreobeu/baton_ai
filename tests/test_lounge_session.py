"""Offline admission and session decision cases A1–A20 and L8 (ADR D3, Spec AC-04).

Synthetic requests against the pure decision functions with an injected clock.  The test
browser shares one cookie jar across all tabs and keeps a separate proof per tab, as a real
browser keeps sessionStorage per tab.  HTTP-level variants live in test_lounge_server.
"""
from __future__ import annotations

import re
import secrets
import threading
import unittest

from baton import lounge_session as ls

PORT = 50123
ORIGIN = f"http://127.0.0.1:{PORT}"
NONCE = "nonce-current"


class Clock:
    def __init__(self):
        self.now = 1_800_000_000.0

    def __call__(self):
        return self.now


class Jar:
    """One host cookie store shared by every tab."""

    def __init__(self):
        self.cookies: dict[str, str] = {}
        self.extra: list[tuple[str, str]] = []

    def header(self) -> str:
        pairs = list(self.cookies.items()) + self.extra
        return "; ".join(f"{n}={v}" for n, v in pairs)

    def apply(self, exchange: ls.Exchange) -> None:
        if exchange.cookie_name:
            self.cookies[exchange.cookie_name] = exchange.session_id
        for name in exchange.expire_cookies:
            self.cookies.pop(name, None)
        self.extra = [(n, v) for n, v in self.extra if n not in exchange.expire_cookies]


def store(clock=None, nonce=NONCE) -> ls.SessionStore:
    return ls.SessionStore(nonce, ORIGIN, clock=clock or Clock())


def enter(s: ls.SessionStore, jar: Jar) -> str:
    token = s.issue_launch_token()
    result = s.exchange(token, origin=ORIGIN, sec_fetch_site="same-origin", cookie_header=jar.header())
    assert result.decision.allowed, result.decision
    jar.apply(result)
    return result.proof


def ask(s, kind, proof, jar, *, origin=ORIGIN, site="same-origin", confirmation=None):
    return s.authorize(kind, proof=proof, cookie_header=jar.header() if isinstance(jar, Jar) else jar,
                       sec_fetch_site=site, origin=origin if kind != ls.READ else None, confirmation=confirmation)


PROOF_SHAPE = re.compile(r"[0-9a-f]{8}\.[A-Za-z0-9_-]{43}")


class SessionDecisionTests(unittest.TestCase):
    def test_authorize_and_exchange_at_exact_idle_and_absolute_deadlines(self):
        for lifetime in ("idle", "absolute"):
            ttl = ls.IDLE_TTL if lifetime == "idle" else ls.ABSOLUTE_TTL
            for offset in (-1, 0, 1):
                for action in ("authorize", "exchange"):
                    with self.subTest(lifetime=lifetime, offset=offset, action=action):
                        clock = Clock()
                        s, jar = store(clock), Jar()
                        old = enter(s, jar)
                        deadline = clock.now + ttl
                        while lifetime == "absolute" and clock.now < deadline - 4:
                            clock.now = min(clock.now + ls.IDLE_TTL - 1, deadline - 4)
                            self.assertTrue(ask(s, ls.READ, old, jar).allowed)
                        clock.now = deadline - 3
                        others = [enter(s, jar) for _ in range(7)]
                        if lifetime == "absolute":
                            clock.now += 1
                            self.assertTrue(ask(s, ls.READ, old, jar).allowed)
                        clock.now = deadline + offset
                        if action == "authorize":
                            verdict = ask(s, ls.READ, old, jar)
                            self.assertEqual((verdict.allowed, verdict.code),
                                             (True, None) if offset < 0 else (False, "proof_expired"))
                        else:
                            new = enter(s, jar)
                            old_result = ask(s, ls.READ, old, jar)
                            expected_code = None if lifetime == "absolute" else "session_ended"
                            self.assertEqual(old_result.code, "proof_expired" if offset >= 0 else expected_code)
                            live = [ask(s, ls.READ, p, jar).allowed for p in others]
                            self.assertEqual(sum(live), 6 if lifetime == "absolute" and offset < 0 else 7)
                            self.assertTrue(ask(s, ls.READ, new, jar).allowed)

    def test_exchange_prunes_absolutely_expired_recently_used_tab_before_lru(self):
        clock = Clock()
        s, jar = store(clock), Jar()
        old = enter(s, jar)
        start = clock.now
        while clock.now < start + ls.ABSOLUTE_TTL - 60:
            clock.now = min(clock.now + ls.IDLE_TTL - 1, start + ls.ABSOLUTE_TTL - 60)
            self.assertTrue(ask(s, ls.READ, old, jar).allowed)
        seven = [enter(s, jar) for _ in range(7)]
        clock.now += 59
        self.assertTrue(ask(s, ls.READ, old, jar).allowed)
        clock.now += 2
        new = enter(s, jar)
        self.assertTrue(all(ask(s, ls.READ, proof, jar).allowed for proof in seven + [new]))
        self.assertEqual(ask(s, ls.READ, old, jar).code, "proof_expired")

    def test_a1_a2_a4_cookie_or_proof_alone_is_not_authority(self):
        s, jar = store(), Jar()
        proof = enter(s, jar)
        session = next(iter(s.sessions.values()))
        used = session.last_used
        self.assertEqual(ask(s, ls.READ, None, jar), ls.Decision.deny(401, "proof_required"))
        self.assertEqual(ask(s, ls.WRITE, None, jar), ls.Decision.deny(401, "proof_required"))
        self.assertEqual(ask(s, ls.READ, proof, Jar()), ls.Decision.deny(401, "proof_required"))
        self.assertEqual(session.last_used, used)

    def test_a5_proof_of_one_session_with_cookie_of_another(self):
        s, first_jar, second_jar = store(), Jar(), Jar()
        first = enter(s, first_jar)
        enter(s, second_jar)
        self.assertEqual(ask(s, ls.READ, first, second_jar), ls.Decision.deny(401, "proof_required"))

    def test_a6_idle_and_absolute_expiry(self):
        clock = Clock()
        s, jar = store(clock), Jar()
        proof = enter(s, jar)
        clock.now += ls.IDLE_TTL - 1
        self.assertTrue(ask(s, ls.READ, proof, jar).allowed)
        clock.now += ls.IDLE_TTL - 1
        self.assertTrue(ask(s, ls.READ, proof, jar).allowed)
        clock.now += ls.IDLE_TTL + 1
        self.assertEqual(ask(s, ls.READ, proof, jar), ls.Decision.deny(401, "proof_expired"))
        clock2 = Clock()
        s2, jar2 = store(clock2), Jar()
        proof2 = enter(s2, jar2)
        while clock2.now < 1_800_000_000.0 + ls.ABSOLUTE_TTL - ls.IDLE_TTL:
            clock2.now += ls.IDLE_TTL - 60
            self.assertTrue(ask(s2, ls.READ, proof2, jar2).allowed)
        clock2.now = 1_800_000_000.0 + ls.ABSOLUTE_TTL + 1
        self.assertEqual(ask(s2, ls.READ, proof2, jar2), ls.Decision.deny(401, "proof_expired"))

    def test_a7_ending_one_session_keeps_the_others(self):
        s, jar = store(), Jar()
        first = enter(s, jar)
        second = enter(s, jar)
        first_id = ask(s, ls.READ, first, jar).session_id
        cookie = s.end_session(first_id)
        self.assertEqual(ask(s, ls.READ, first, jar), ls.Decision.deny(401, "session_ended"))
        self.assertTrue(ask(s, ls.READ, second, jar).allowed)
        self.assertTrue(cookie.startswith(ls.COOKIE_PREFIX))
        self.assertIn(cookie, jar.cookies)
        expire = ls.cookie_header_value(cookie, "", expire=True)
        self.assertIn("Max-Age=0", expire)
        # After a server restart (new nonce) the surviving session is from the previous instance.
        self.assertEqual(ask(store(nonce="nonce-next"), ls.READ, second, jar), ls.Decision.deny(401, "instance_changed"))

    def test_a8_proof_of_another_instance(self):
        old, jar = store(nonce="nonce-old"), Jar()
        proof = enter(old, jar)
        self.assertEqual(ask(store(), ls.READ, proof, jar), ls.Decision.deny(401, "instance_changed"))

    def test_a9_writes_require_the_exact_origin(self):
        s, jar = store(), Jar()
        proof = enter(s, jar)
        for origin in (None, f"http://127.0.0.1:{PORT + 1}", f"http://localhost:{PORT}"):
            with self.subTest(origin=origin):
                self.assertEqual(ask(s, ls.WRITE, proof, jar, origin=origin), ls.Decision.deny(403, "origin_rejected"))
        self.assertTrue(ask(s, ls.WRITE, proof, jar).allowed)

    def test_a10_fetch_metadata_must_be_same_origin(self):
        s, jar = store(), Jar()
        proof = enter(s, jar)
        for kind in (ls.READ, ls.WRITE):
            for site in ("same-site", "cross-site"):
                with self.subTest(kind=kind, site=site):
                    self.assertEqual(ask(s, kind, proof, jar, site=site), ls.Decision.deny(403, "origin_rejected"))
        self.assertTrue(ask(s, ls.READ, proof, jar, site=None).allowed)

    def test_a11_planted_cookie_with_the_same_name(self):
        s, jar = store(), Jar()
        proof = enter(s, jar)
        name, value = next(iter(jar.cookies.items()))
        planted = f"{name}=planted-value; {name}={value}"
        self.assertTrue(ask(s, ls.READ, proof, planted).allowed)
        self.assertEqual(ask(s, ls.READ, proof, f"{name}=planted-value"), ls.Decision.deny(401, "proof_required"))
        other = f"baton_lounge_sid_000000000000={value}"
        self.assertEqual(ask(s, ls.READ, proof, other), ls.Decision.deny(401, "proof_required"))

    def test_a12_l8_launch_tokens_are_single_use_and_short_lived(self):
        clock = Clock()
        s = store(clock)
        token = s.issue_launch_token()
        ok = s.exchange(token, origin=ORIGIN, sec_fetch_site=None, cookie_header="")
        self.assertTrue(ok.decision.allowed)
        sessions = len(s.sessions)
        self.assertEqual(s.exchange(token, origin=ORIGIN, sec_fetch_site=None, cookie_header="").decision,
                         ls.Decision.deny(401, "proof_required"))
        late = s.issue_launch_token()
        clock.now += 61
        self.assertFalse(s.exchange(late, origin=ORIGIN, sec_fetch_site=None, cookie_header="").decision.allowed)
        foreign = store(nonce="nonce-other").issue_launch_token()
        self.assertFalse(s.exchange(foreign, origin=ORIGIN, sec_fetch_site=None, cookie_header="").decision.allowed)
        self.assertFalse(s.exchange("unknown", origin=ORIGIN, sec_fetch_site=None, cookie_header="").decision.allowed)
        for origin in (None, f"http://127.0.0.1:{PORT + 1}"):
            fresh = s.issue_launch_token()
            self.assertEqual(s.exchange(fresh, origin=origin, sec_fetch_site=None, cookie_header="").decision,
                             ls.Decision.deny(403, "origin_rejected"))
        self.assertEqual(len(s.sessions), sessions)

    def test_a13_cookie_alone_cannot_exchange_or_extend(self):
        clock = Clock()
        s, jar = store(clock), Jar()
        enter(s, jar)
        session = next(iter(s.sessions.values()))
        before = (session.issued, session.last_used)
        clock.now += 60
        result = s.exchange(None, origin=ORIGIN, sec_fetch_site="same-origin", cookie_header=jar.header())
        self.assertEqual(result.decision, ls.Decision.deny(401, "proof_required"))
        self.assertIsNone(result.proof)
        self.assertEqual(len(s.sessions), 1)
        self.assertEqual((session.issued, session.last_used), before)

    def test_a14_reopen_sequence(self):
        s, jar = store(), Jar()
        tab1 = enter(s, jar)
        self.assertTrue(ask(s, ls.READ, tab1, jar).allowed)  # same tab reload keeps its proof
        self.assertEqual(ask(s, ls.READ, None, jar), ls.Decision.deny(401, "proof_required"))  # new tab, no proof
        tab2 = enter(s, jar)  # icon: new launch token, no user input
        self.assertTrue(ask(s, ls.READ, tab2, jar).allowed)
        self.assertTrue(ask(s, ls.READ, tab1, jar).allowed)

    def test_a15_privileged_actions_need_a_bound_confirmation(self):
        clock = Clock()
        s, jar = store(clock), Jar()
        proof = enter(s, jar)
        enter(s, Jar())
        me = ask(s, ls.READ, proof, jar).session_id
        them = next(sid for sid in s.sessions if sid != me)
        installs = []

        def privileged(confirmation):
            decision = ask(s, ls.PRIVILEGED, proof, jar, confirmation=confirmation)
            if decision.allowed:
                installs.append(confirmation)
            return decision
        deny = ls.Decision.deny(403, "confirmation_required")
        self.assertEqual(privileged(None), deny)
        token = s.issue_confirmation(them, "install", "skill", "h1")
        self.assertEqual(privileged((token, "install", "skill", "h1")), deny)
        token = s.issue_confirmation(me, "install", "skill", "h1")
        self.assertEqual(privileged((token, "install", "skill", "h2")), deny)
        token = s.issue_confirmation(me, "install", "skill", "h1")
        self.assertTrue(privileged((token, "install", "skill", "h1")).allowed)
        self.assertEqual(privileged((token, "install", "skill", "h1")), deny)
        token = s.issue_confirmation(me, "install", "skill", "h1")
        clock.now += ls.CONFIRMATION_TTL + 1
        self.assertEqual(privileged((token, "install", "skill", "h1")), deny)
        self.assertEqual(len(installs), 1)

    def test_consumed_confirmation_is_recorded_inside_the_same_store_transition(self):
        """Unit 2 F5: ``on_consume`` runs once, under the store lock, only for a consumed approval."""
        s, jar = store(), Jar()
        proof = enter(s, jar)
        me = ask(s, ls.READ, proof, jar).session_id
        recorded = []

        def on_consume(session_id):
            recorded.append((session_id, s._lock._is_owned()))

        def privileged(confirmation):
            return s.authorize(ls.PRIVILEGED, proof=proof, cookie_header=jar.header(), sec_fetch_site="same-origin",
                               origin=ORIGIN, confirmation=confirmation, on_consume=on_consume)
        token = s.issue_confirmation(me, "install", "skill", "h1")
        self.assertFalse(privileged((token, "install", "skill", "h2")).allowed)
        self.assertEqual(recorded, [])
        token = s.issue_confirmation(me, "install", "skill", "h1")
        self.assertTrue(privileged((token, "install", "skill", "h1")).allowed)
        self.assertFalse(privileged((token, "install", "skill", "h1")).allowed)
        self.assertEqual(recorded, [(me, True)])

    def test_a16_launcher_only_routes(self):
        key = "launch-key"
        check = ls.SessionStore.launcher_check
        self.assertEqual(check(key_header=key, launch_key=key, origin_header=ORIGIN), ls.Decision.deny(403, "launcher_only"))
        self.assertEqual(check(key_header="wrong", launch_key=key, origin_header=None), ls.Decision.deny(403, "launcher_only"))
        self.assertEqual(check(key_header=None, launch_key=key, origin_header=None), ls.Decision.deny(403, "launcher_only"))
        self.assertTrue(check(key_header=key, launch_key=key, origin_header=None).allowed)

    def test_a18_session_limit_ends_only_the_least_recently_used(self):
        clock = Clock()
        s, jar = store(clock), Jar()
        proofs = [enter(s, jar) for _ in range(ls.SESSION_LIMIT)]
        for proof in proofs[1:]:
            clock.now += 1
            self.assertTrue(ask(s, ls.READ, proof, jar).allowed)
        ninth = enter(s, jar)
        self.assertEqual(ask(s, ls.READ, proofs[0], jar), ls.Decision.deny(401, "session_ended"))
        for proof in proofs[1:] + [ninth]:
            self.assertTrue(ask(s, ls.READ, proof, jar).allowed)
        small, small_jar = store(clock), Jar()
        few = [enter(small, small_jar) for _ in range(ls.SESSION_LIMIT)]
        self.assertTrue(all(ask(small, ls.READ, p, small_jar).allowed for p in few))

    def test_a18b_concurrent_admission_is_serialized_at_the_last_slot(self):
        """Corrective finding 4: two legitimate tabs exchange while seven sessions exist.

        Tab A pauses inside its exchange (in the random source, after its capacity check) at an
        explicit synchronization point.  Tab B must not enter the store until A has finished, so
        the bound stays eight and exactly one least-recently-used session is ended.
        """
        clock = Clock()
        inside, release = threading.Event(), threading.Event()
        armed = {"on": False}

        def token(size):
            if armed["on"]:
                armed["on"] = False
                inside.set()
                self.assertTrue(release.wait(10))
            return secrets.token_urlsafe(size)
        s = ls.SessionStore(NONCE, ORIGIN, clock=clock, token=token)
        jar = Jar()
        for _ in range(ls.SESSION_LIMIT - 1):
            clock.now += 1
            enter(s, jar)
        tokens = [s.issue_launch_token(), s.issue_launch_token()]
        results = {}

        def exchange(name, value):
            results[name] = s.exchange(value, origin=ORIGIN, sec_fetch_site="same-origin", cookie_header="")
        armed["on"] = True
        first = threading.Thread(target=exchange, args=("a", tokens[0]))
        first.start()
        self.assertTrue(inside.wait(10))
        second = threading.Thread(target=exchange, args=("b", tokens[1]))
        second.start()
        second.join(0.3)
        blocked_while_a_inside = second.is_alive()
        release.set()
        first.join(10)
        second.join(10)
        self.assertTrue(blocked_while_a_inside)
        self.assertTrue(results["a"].decision.allowed and results["b"].decision.allowed)
        self.assertEqual(len(s.sessions), ls.SESSION_LIMIT)
        self.assertEqual(sum(reason == "session_ended" for _, reason in s.ended), 1)
        self.assertEqual(s.launch_tokens, {})

    def test_a18c_one_use_token_and_end_session_under_concurrency(self):
        """The same launch token sent by two threads admits once; ending and authorizing the
        same session concurrently never leaves it half-ended."""
        for _ in range(20):
            s, jar = store(), Jar()
            token = s.issue_launch_token()
            barrier = threading.Barrier(2)
            outcomes = []

            def exchange():
                barrier.wait(5)
                outcomes.append(s.exchange(token, origin=ORIGIN, sec_fetch_site="same-origin",
                                           cookie_header="").decision.allowed)
            threads = [threading.Thread(target=exchange) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(10)
            self.assertEqual(sorted(outcomes), [False, True])
            proof = enter(s, jar)
            target = [x for x in s.sessions.values() if x.proof_hash == ls._hash(proof)][0]
            barrier = threading.Barrier(2)
            decisions = []

            def end():
                barrier.wait(5)
                s.end_session(target.session_id)

            def read():
                barrier.wait(5)
                decisions.append(ask(s, ls.READ, proof, jar))
            threads = [threading.Thread(target=end), threading.Thread(target=read)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(10)
            self.assertNotIn(target.session_id, s.sessions)
            self.assertIn(decisions[0], (ls.Decision(True, 200, None, target.session_id),
                                         ls.Decision.deny(401, "session_ended")))
            self.assertEqual(ask(s, ls.READ, proof, jar), ls.Decision.deny(401, "session_ended"))

    def test_a19_session_state_table(self):
        def fresh():
            clock = Clock()
            s, jar = store(clock), Jar()
            proof = enter(s, jar)
            # Closing a tab sends nothing; restoring presents the same proof and cookie.
            self.assertTrue(ask(s, ls.READ, proof, jar).allowed)
            return clock, s, jar, proof
        clock, s, jar, proof = fresh()
        clock.now += ls.IDLE_TTL - 1
        self.assertTrue(ask(s, ls.READ, proof, jar).allowed)
        clock, s, jar, proof = fresh()
        clock.now += ls.IDLE_TTL + 1
        self.assertEqual(ask(s, ls.READ, proof, jar), ls.Decision.deny(401, "proof_expired"))
        clock, s, jar, proof = fresh()
        while clock.now < 1_800_000_000.0 + ls.ABSOLUTE_TTL:
            clock.now += ls.IDLE_TTL - 1
            ask(s, ls.READ, proof, jar)
        clock.now = 1_800_000_000.0 + ls.ABSOLUTE_TTL + 1
        self.assertEqual(ask(s, ls.READ, proof, jar), ls.Decision.deny(401, "proof_expired"))
        clock, s, jar, proof = fresh()
        s.end_session(ask(s, ls.READ, proof, jar).session_id)
        self.assertEqual(ask(s, ls.READ, proof, jar), ls.Decision.deny(401, "session_ended"))
        self.assertEqual(ask(store(clock, nonce="restarted"), ls.READ, proof, jar), ls.Decision.deny(401, "instance_changed"))
        for _ in range(ls.ENDED_LIMIT):
            enter(s, Jar())
            s.end_session(next(iter(s.sessions)))
        self.assertEqual(ask(s, ls.READ, proof, jar), ls.Decision.deny(401, "proof_required"))
        self.assertEqual(len(s.sessions), 0)

    def test_a20_sessions_in_one_cookie_jar_do_not_overwrite_each_other(self):
        s, jar = store(), Jar()
        jar.extra = [(f"baton_lounge_sid_{i:012x}", "old") for i in range(20)]
        jar.extra.append(("baton_lounge_sid_ffffffffffff", "other-port"))
        first = enter(s, jar)
        first_cookie = dict(jar.cookies)
        second = enter(s, jar)
        names = list(jar.cookies)
        self.assertEqual(len(names), 2)
        self.assertNotEqual(names[0], names[1])
        self.assertEqual(jar.cookies[names[0]], first_cookie[names[0]])
        self.assertTrue(ask(s, ls.READ, first, jar).allowed)
        self.assertTrue(ask(s, ls.READ, second, jar).allowed)
        result = s.exchange(s.issue_launch_token(), origin=ORIGIN, sec_fetch_site=None,
                            cookie_header="; ".join([f"baton_lounge_sid_{i:012x}=x" for i in range(40)]
                                                    + [f"{n}={v}" for n, v in jar.cookies.items()]))
        self.assertLessEqual(len(result.expire_cookies), ls.UNKNOWN_COOKIE_EXPIRY_LIMIT)
        self.assertFalse(set(result.expire_cookies) & set(jar.cookies))
        cookie = s.end_session(ask(s, ls.READ, first, jar).session_id)
        self.assertEqual(cookie, names[0])
        self.assertTrue(ask(s, ls.READ, second, jar).allowed)

    def test_proofs_have_the_instance_tag_and_are_stored_only_as_hashes(self):
        s, jar = store(), Jar()
        proof = enter(s, jar)
        self.assertRegex(proof, PROOF_SHAPE)
        self.assertTrue(proof.startswith(ls.instance_tag(NONCE) + "."))
        session = next(iter(s.sessions.values()))
        self.assertNotIn(proof, repr(session))
        self.assertNotIn(proof, repr(s.__dict__))


if __name__ == "__main__":
    unittest.main()
