# Private accounts (up to five people)

Accounts and password changes stay in Supabase. There is no signup page, invitation email service, or in-app account administration. Each enabled person has a private workout tracker and their own editable starting program. The original account keeps its existing history. PC coaching and videos remain available only to the original PC owner.

## Add someone

After deploying the multi-user implementation:

1. In your Supabase project, open **Authentication → Users → Add user → Create new user**. Set their email and password. Confirm the email when creating the account if you are managing access manually. Keep public signup disabled.
2. Copy the new user's **User UID**. In the app hosting service's environment variables, add it to `ADDITIONAL_USER_IDS`. Use commas between UUIDs, for example `second-user-uuid,third-user-uuid`. These are user IDs, not email addresses. Leave `OWNER_USER_ID` unchanged.
3. Save the environment change and redeploy/restart the app. Startup creates the new private tracker. Give the person the existing app URL and their credentials privately.

There can be five accounts total, including the owner. Creating a Supabase account alone does not grant app access. New accounts start with the default program and no workouts, weight entries, goals, or imported history from the owner. At first login, the person can optionally name a split and enter one workout day per line; leaving the builder blank keeps the starter split. Rest days and exercise assignments can be added later in Program.

An optional `ONBOARDING_SPLIT_EMAIL`, `ONBOARDING_SPLIT_NAME`, `ONBOARDING_SPLIT_DAYS` and `ONBOARDING_SPLIT_REST_AFTER` preset can prefill the builder for one verified email. Use `|` between workout day names and comma-separated 1-based day numbers for rest slots. Keep the target email in deployment settings rather than source control. The person can edit the prefilled values before saving.

## Password changes and removal

Manage password changes in Supabase as agreed. No email delivery or password-reset screen is needed in this app.

To remove access, remove the UUID from `ADDITIONAL_USER_IDS` and redeploy. The server checks the configured list on every authenticated request, including refreshed sessions. Existing workout data is retained; adding the same UUID back restores access. Do not delete and recreate a Supabase account as a password-reset method: a newly created account has a different UUID and a different tracker.

## Deployment and storage notes

- Deploy the source before adding people. Use the actual hosting service's environment settings (Render Environment or Vercel Environment Variables); never put database credentials in Git or chat.
- Use the existing direct or **session-mode** PostgreSQL connection. Transaction-mode poolers are not supported because this adapter uses session-level database roles and search paths.
- Startup needs the existing server database account's schema/table ownership and `CREATEROLE` permission. Provisioning errors stop startup rather than falling back to shared data. Private schemas must remain outside Supabase's exposed API schemas.
- The original schema is `gymtracker`; added users get deterministic `gym_<UUID_without_dashes>` schemas. A stored ownership binding prevents changing `OWNER_USER_ID` from transferring existing data. Every schema runs the same numbered migrations.
- Runtime connections assume a restricted, non-login role with access only to the selected account's schema. RLS is enabled on all tenant tables. Auth identity comes from Supabase's verified `/user` response or refresh response, never form/query parameters or user-editable metadata. Pool return resets both role and schema, including error paths.
- Each user has their own exercise/program library. Backup procedures must include **all** private account schemas. The old single-owner cloud transfer utility still targets `gymtracker`; do not use it to restore another user's data.
- Browser drafts are scoped to the account. Switching users clears old drafts/notifications and reloads other tabs. Logout clears browser storage where supported; restored browser-history pages reload authentication. Saved database workouts are unaffected.

## Release checks

Run the Python suite against a disposable local PostgreSQL database (`TEST_POSTGRES_URL`) and the JavaScript tests. Never run the reset fixtures against production. The multi-user tests cover role isolation, cross-account reads/writes, owner-binding protection, reused connections, concurrent HTTP requests, exports, guessed workout IDs, untrusted user IDs in forms, refresh/revocation, and browser account switching.

Before live use, verify two real Supabase accounts on the deployed app: each can log workouts and edit their own program, while History/Progress/export show only their own records. Confirm the owner history is unchanged. A physical Safari shared-device sign-out/sign-in check is still required.

Reference: [Supabase database roles](https://supabase.com/docs/guides/database/postgres/roles).
