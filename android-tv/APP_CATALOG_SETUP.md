# Android TV App Catalog — Setup

`AppCatalog.kt` adds a read-only Kotlin helper that discovers launchable apps and starts the selected app. It does not disable or uninstall anything.

## 1. Add the Kotlin file

Copy `app-catalog/src/main/java/com/example/nexatv/AppCatalog.kt` into your Android Studio app at:

`app/src/main/java/com/example/nexatv/AppCatalog.kt`

If your project package differs, update the first line to match your app package.

## 2. Declare package visibility

In `app/src/main/AndroidManifest.xml`, add this directly under the root `<manifest>` element and outside `<application>`:

```xml
<queries>
    <intent>
        <action android:name="android.intent.action.MAIN" />
        <category android:name="android.intent.category.LEANBACK_LAUNCHER" />
    </intent>
    <intent>
        <action android:name="android.intent.action.MAIN" />
        <category android:name="android.intent.category.LAUNCHER" />
    </intent>
</queries>
```

This lets Android 11+ expose apps matching launcher intents without requesting broad package visibility.

## 3. Load apps in an Activity or Compose screen

```kotlin
val catalog = AppCatalog(this)
val apps = catalog.loadLaunchableApps()

// When a TV remote user selects an app:
catalog.launch(apps[selectedIndex])
```

In Compose, load this list from a lifecycle-aware ViewModel or a one-time `LaunchedEffect`, then display it in a row/grid. Give each app tile a focusable modifier and a clear focused state so the D-pad can move between tiles.

## Behavior and limitations

- Prefers Android TV / Google TV apps that declare `LEANBACK_LAUNCHER`.
- Falls back to standard `LAUNCHER` apps if no TV apps are found (useful in the emulator).
- Excludes NEXA TV itself.
- Sorts app names alphabetically.
- Uses the package launch intent when available.
- This helper is not yet connected to the existing home screen UI; wire it into the Compose screen and test on the emulator.