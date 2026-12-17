# NEXA TV

**A Smart TV-style Android TV / Google TV launcher and privacy toolkit.**

NEXA TV is a student-built, hackathon project exploring a clean remote-friendly TV home screen, DNS-based ad and tracker filtering, app risk information, safe device debloating with rollback, and before/after performance reporting.

> **Project status:** Planning and repository foundation. Features are not implemented or verified yet. Streaming ad blocking varies by platform; NEXA TV will report measured results honestly and will not promise universal ad removal.

## Goals

- Provide an Android TV-style home screen with clear icons, readable labels, and D-pad navigation.
- Keep Google Play Store available so users can install apps.
- Use one user-approved DNS filtering service and curated blocklist sources to reduce ads and trackers where technically possible.
- Test YouTube, Netflix, Prime Video, and other services; document what is and is not blocked.
- Include an app risk tracker with **Low**, **Medium**, **High**, or **Unknown** ratings and an explanation for each result.
- Build a PC-side Python/ADB debloater with a backup and one-command restore for changes it makes.
- Record actual before/after performance measurements without inventing improvements.
- Default to **English**, with **Telugu, Hindi, Tamil, Kannada, and Malayalam**; remember the selected language.

## Architecture

```mermaid
flowchart TD
    TV[NEXA TV Android APK - Kotlin] --> UI[Smart TV Launcher and D-pad UI]
    TV --> DNS[DNS Protection - Android VpnService]
    TV --> RISK[App Risk Tracker]
    TV --> LANG[English + 5 Indic Languages]
    TV --> PLAY[Installed Apps and Play Store]

    PC[Python Debloater on PC] --> ADB[ADB over Local Network]
    ADB --> SCAN[Device and Package Scanner]
    SCAN --> BACKUP[Backup Original States]
    BACKUP --> APPLY[User-Approved Debloat Changes]
    APPLY --> VERIFY[Verify and Benchmark]
    VERIFY --> RESTORE[One-Command Restore]

    DNS --> TEST[Streaming Ad and Tracker Tests]
    TEST --> REPORT[Honest Results and Limitations]
```

### Main components

| Component | Planned technology | Responsibility |
|---|---|---|
| TV launcher | Kotlin, Android SDK | TV home screen, D-pad navigation, app shortcuts |
| App access | Android app discovery/intents | List and launch apps; retain Play Store access |
| DNS protection | Android `VpnService` | One local DNS filtering path and blocklist management |
| Risk tracker | Kotlin | Explain risk indicators and Low/Medium/High/Unknown results |
| Localization | Android resources | English default, Telugu, Hindi, Tamil, Kannada, Malayalam |
| Debloater | Python + ADB | Scan packages and apply approved, device-supported changes |
| Backup/restore | Python + JSON | Save original states and restore changes made by NEXA |
| Benchmarking | Python + ADB | Capture comparable before/after device measurements |
| Tutorial video | Remotion | Programmatically render setup and usage walkthrough |

## Build order

1. **Repository and environment** — folder structure, README, Git hygiene, Android/Python tool setup.
2. **Android TV shell** — create the APK, launcher layout, D-pad focus, app cards, and Play Store shortcut.
3. **Localization** — English default plus five Indic languages, with saved preference.
4. **Python/ADB foundation** — connect to an authorized Android TV, inspect device information, and scan packages read-only.
5. **Safe debloating and rollback** — back up state first, apply explicit approved actions, verify, and restore in one command.
6. **DNS protection** — implement one DNS filtering service, user consent, blocklist configuration, status UI, and safe stop/disable.
7. **Streaming tests** — test YouTube, Netflix, Prime Video, and other selected apps; record blocked requests and remaining ads. DNS filtering cannot guarantee removal of ads served from the same domains as content.
8. **App Risk Tracker** — collect available app/permission signals, explain findings, and avoid presenting heuristic scores as definitive malware detection.
9. **Performance reporting** — capture real baseline and post-change metrics on the same device under comparable conditions.
10. **Documentation and demo** — tests, installation/usage guide, Remotion video, final live demo, and review before publishing.

## Safety and honest reporting

- Device changes require explicit user approval and a saved backup.
- Restore targets the changes NEXA TV made; it is not a factory reset.
- Some OEM system packages cannot be disabled on stock devices. Protected packages must not be blindly removed.
- DNS filtering may block trackers and some ad domains, but cannot reliably remove every in-app or streaming ad.
- Risk ratings are indicators with reasons, not a guarantee that an app is safe or malicious.
- Never commit passwords, API keys, signing keys, personal device identifiers, or private configuration.
- Do not claim a feature works until its test output has been reviewed.

## Planned repository layout

```text
cleanview-tv/
├── android-tv/       # Kotlin Android TV APK
├── debloater/        # Python + ADB device management
├── dns/              # DNS filtering configuration and source notes
├── docs/             # Architecture, setup, safety, testing, demo guides
├── tests/            # Unit and integration tests
├── video/            # Remotion tutorial source
├── scripts/          # Developer and build helper scripts
├── .gitignore
└── README.md
```

## Development environment

Planned tools:

- Android Studio and Android SDK
- Kotlin / Gradle
- Python 3.11+
- Android SDK Platform Tools (ADB)
- Node.js for Remotion
- Git

Exact versions and setup commands will be added as implementation begins and are verified.

## Testing and demo checklist

- [ ] Launcher opens on an Android TV / Google TV target
- [ ] D-pad focus and app launching work
- [ ] Play Store remains accessible
- [ ] Language changes persist after restart
- [ ] DNS filtering permission and status are clear
- [ ] Streaming ad/blocking results are measured and accurately reported
- [ ] Risk levels show understandable reasons
- [ ] Debloat actions back up state and require approval
- [ ] Restore returns changed package/settings states to their recorded originals
- [ ] Before/after measurements come from the target device
- [ ] README and programmatically rendered tutorial are complete

## Project status

NEXA TV is under development for a 2-day hackathon. This README describes the planned architecture and build roadmap, not a claim that the features already work.

## License

License selection is pending. A license will be added before public release.
