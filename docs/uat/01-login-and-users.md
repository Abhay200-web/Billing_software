# 01 Login and users

Rules from the SRS (FR-SEC) and decision D14. Start with one administrator account.

| Step | Do this | Expect | Result |
|---|---|---|---|
| 1 | Sign in with the administrator's right password. | You get in. | |
| 2 | Sign out, then sign in with a wrong password. | A plain message says it is wrong. You are not in. | |
| 3 | Type the wrong password five times in a row for one account. | The account is locked. A plain message says to ask an administrator. | |
| 4 | Type the right password for the locked account. | Still locked. | |
| 5 | An administrator unlocks the account, then you sign in with the right password. | You get in. The wrong-password count starts again. | |
| 6 | Try to lock the only active administrator by typing five wrong passwords. | The last administrator is never locked. | |
| 7 | Create a user with a password of five characters. | Refused: a password needs at least six characters. | |
| 8 | Create a user with a six-character password and give them only some screens. | The user can open only those screens. The others are not in their menu. | |
| 9 | Sign in as that user and try to reach a screen they were not given. | Refused with a plain message. | |
| 10 | Switch a user off, then try to sign in as them. | Refused: "This account is switched off. Ask an administrator." | |
| 11 | Open the activity log as an administrator. | Every sign-in, lock, unlock and user change above is listed with the user and time. | |
| 12 | Open the saved passwords in the data file with any tool. | Passwords are not readable text. | |

**Pending Q:** none.
