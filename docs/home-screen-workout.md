# Home Screen and workout shortcut

The app icon matches the current cream `#EEEADD` and red `#C52B32` palette.
The SVG is `app/static/icon.svg`; PNG sizes 32, 180, 192 and 512 are generated
by `python scripts/generate_icons.py`. The manifest opens Overview in standalone
mode. Apple uses the 180px touch icon.

After deployment, open the HTTPS app in Safari, choose Share → Add to Home
Screen, then launch Workout from its icon. An existing shortcut may need to be
re-added for iOS to refresh its artwork.

Start a workout, expand **Lock-screen shortcut**, and tap **Enable workout
notification**. Permission is requested only from that tap. The preference is
remembered on this device. Automatic delivery happens once per workout, with a
device-local record kept across app restarts. Reopening on the same lift does not
send again. After the notification is tapped or dismissed, it is not recreated
automatically for that workout. Toggle notifications off and on to request it
again. Clearing app storage clears this delivery record.
The notification shows the current selected lift;
tapping opens the same workout and exercise. Later lift changes replace the
same tagged notification silently, only while that notification still exists.
Successful workout completion closes it;
unsaved or unconfirmed sets still block completion. Turn it off from the same
control. Workout names and lift names are visible to anyone viewing notifications.

This is a device-local browser notification, not server push to another phone.
Updates require the workout page to be running. HTTPS and a browser supporting
service-worker notifications are required. iPhone requires the installed Home
Screen web app; phone settings control lock-screen visibility. Notifications can
be dismissed or removed by the OS, and closing/deleting a workout elsewhere does
not clear this device's notification. No private pages are cached by the worker.

Uber-style pinned iPhone Live Activities require a native iOS app with ActivityKit
and a widget extension. This web implementation does not provide that capability.
Physical iPhone notification delivery, persistence, app-return behavior, and
responsive visual acceptance remain to be verified after deployment.

Validation: `python -m pytest -q` and
`node --test tests/workout-notification.test.cjs tests/workout-worker.test.cjs`.
