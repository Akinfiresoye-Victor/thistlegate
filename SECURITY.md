# Security policy

## Supported versions

Security fixes are applied to the latest published release. Alpha releases may
change quickly, so reproduce findings against the current `main` branch and
latest package release.

## Reporting a vulnerability

Do not open a public issue for a suspected vulnerability.

Please report security issues privately through GitHub Security Advisories:

1. Open the repository on GitHub.
2. Go to **Security**.
3. Select **Advisories**.
4. Select **Report a vulnerability**.
5. Describe the affected versions and provide a minimal reproduction.

Include as much of the following as is relevant:

- affected version or commit;
- configuration and operating system;
- proof of concept;
- expected and actual behavior;
- impact and suggested mitigation;
- logs or screenshots that do not contain secrets.

Do not include credentials, private keys, customer data, or unredacted evidence
files.

## Response expectations

The maintainer will acknowledge a report as soon practical, investigate the
impact, prepare a fix, and coordinate disclosure where appropriate. Response
and resolution times cannot be guaranteed because this is alpha software.

## Threat model

thistlegate's default local notary is not a security boundary against code that
can read or modify its `data_dir`. Public deployments must protect evidence
directories, keys, logs, and provider credentials using normal operating-system
and application controls.

Do not assume thistlegate prevents every hallucination or substitutes for
provider-side authorization and transaction controls.