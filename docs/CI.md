# CI maintenance: shared Keycloak fixture

The full-stack bootstrap workflow now runs `tests/integration/keycloak_master_role_mapping.py` immediately after the disposable Keycloak instance becomes ready, before profile configuration and all existing bootstrap/security E2E steps. This replaces the independent `keycloak-integration.yml` workflow.

Both workflows used the same Keycloak 26.3.5 image, imported realm and CI administrator credentials. Sharing that instance removes one hosted runner and one duplicate Keycloak startup per PR/main validation event. No fixed runner-minute or billing savings are claimed.

## Isolation and coverage

The role-mapping test retains its original role assignment, enablement, retry and unrelated-identity assertions. It requires the two exact fixture usernames to be absent and the master role to have no members before starting. Its `finally` block deletes only those fixture identities, checks successful deletion and verifies that their master membership is gone. Pre-existing fixture identities or master members cause failure before test execution or cleanup. Other identities are preserved. Cleanup failure fails the step and prevents subsequent E2E tests from running on a dirty fixture.

The real Keycloak-backed role test runs before the unchanged ownership-profile, disabled-enrollment, SMTP action-link, bootstrap, invitation, browser-session, authorization and provisioning scenarios. PostgreSQL migration setup, reservation/concurrency validation, frontend OIDC tests, backend policy checks and existing service versions remain unchanged. Separate PostgreSQL fixtures remain separate because those suites require different databases and state.

## Validation and rollout

Seven local workflow tests cover success, partial failure, failure before creation, pre-existing identities/master membership, deletion failure and preservation of unrelated identities. The original role-mapping exercise body is preserved verbatim, and all pre-existing full-stack workflow steps retain their order and content.

Before merging this change, require `backend`, `frontend`, `reservation` and the full `master-bootstrap-e2e` run to pass, including role mapping and every subsequent E2E step. The live ruleset requires backend/frontend/reservation; the longer E2E must also be inspected before merging this consolidation. Do not enable auto-merge based only on the shorter required checks. No check requirement or repository setting is changed.

Manual full-stack validation is available from the existing master-bootstrap E2E workflow after this change. The old standalone role-mapping workflow filename is retired. To roll back, revert the consolidation PR so its separate server/workflow returns and the test ordering is restored together.
