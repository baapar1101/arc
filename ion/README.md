# ion

Ion, the next Hesabix app on Arc.

## Installers

From the Arc repo root:

```powershell
.\build_ion_release.ps1
.\build_ion_release.ps1 -Publish
```

Outputs:

- Windows MSI: `installer/windows/dist/ion-windows.<version>.msi`
- Android APK: `installer/android/dist/ion-android.<version>.apk`

Forgejo releases are published to `hesabix/ion` so they do not replace Hesabix Arc `releases/latest`.
