# AI usage record for the v0 baseline

Date: 27 October 2026.
Tool: Codex in the ChatGPT desktop environment. Exact selected model identifier was not exposed in this task and should be recorded by the group from its own settings.

## Purpose and representative instructions

- User: "make a page in cherry after dark".
- User: "can you give me all the pages and everything one hundred percent complete".
- User clarification: "Full application with database and no security".
- Interpretation communicated before implementation: create a functional v0 baseline without dedicated hardening, retaining ordinary password hashing and parameterised queries rather than deliberately introducing weaknesses.

## Output and affected files

AI generated the full local implementation, synthetic seed data, styling, functional test suite and supporting documentation. See the `v0` Git commit/tag for exact source provenance and inspect the files rather than assuming their correctness.

## Assistant-run checks

- Python source compilation and JavaScript syntax checks.
- Three functional integration tests using temporary databases and the actual HTTP request handler: guest booking/host check-in; event lifecycle/capacity; accounts/admin/pages. Passed on 27 October 2026.
- Browser inspection of homepage, login, discovery, event detail, booking, confirmation/printable ticket, profile, logout, host studio and event editor.
- Actual synthetic guest sign-in and booking through the browser, followed by host sign-in and editor inspection.
- Mobile event editor visually inspected at a 390-pixel viewport.

These checks were performed by the assistant. They are not the students' independent verification, and they are not a complete security evaluation. No SAST, DAST, concurrency security assessment or claimed proof of production security was performed.

## Student checks still required

Each group member should run the application and tests in their own environment, inspect the code relevant to their requirements, record representative requests and responses, conduct their manual tests, run SAST/DAST, and give evidence-based security verdicts. Add tools/models, representative prompts, commits, actual evidence and limitations as the project develops.

## Readability update

27 October 2026: source files reformatted for readable indentation and spacing; folder guide added. Python AST equivalence checked during reformatting. JavaScript syntax checks and the three functional tests passed after formatting. The original v0 tag remains unchanged.

## v2 Person 1 implementation

20 November 2026. Codex implemented the supplied accounts, permissions and data protection brief on `v2/person-1`. The changes cover the Python server and shared security helpers, browser authentication and CSRF requests, dependencies and operator documentation. Design decisions and the Person 2 integration contract are recorded in the README. This was implementation only. Functional and security tests were deferred.

An implementation follow-up bound sessions to the role at authentication, scoped ticket references to individual booking reads, serialized enrollment approval updates and tightened role-edit input. The browser now requests a single booking to render its ticket. Functional and security tests remain deferred.

## v2 Person 2 implementation

20 November 2026. Codex implemented the supplied booking, ticket and infrastructure brief in the current v2 working tree. Changes cover hold-based checkout, atomic transfer and admission, SQLite migration, server validation, browser protections, local TLS configuration and dependency pins. The README records checkout retry behaviour, lifecycle choices and shared controls. Functional and security testing were deferred.
