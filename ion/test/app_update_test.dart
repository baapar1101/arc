import 'package:flutter_test/flutter_test.dart';
import 'package:ion/update/app_release_version.dart';

void main() {
  group('AppReleaseVersion', () {
    test('parses Forgejo-style tags', () {
      expect(AppReleaseVersion.tryParse('0.1.1'), const AppReleaseVersion(0, 1, 1));
      expect(AppReleaseVersion.tryParse('v0.1.1'), const AppReleaseVersion(0, 1, 1));
      expect(
        AppReleaseVersion.tryParse('0.1.1+3'),
        const AppReleaseVersion(0, 1, 1),
      );
    });

    test('rejects invalid strings', () {
      expect(AppReleaseVersion.tryParse(null), isNull);
      expect(AppReleaseVersion.tryParse(''), isNull);
      expect(AppReleaseVersion.tryParse('1.0'), isNull);
      expect(AppReleaseVersion.tryParse('abc'), isNull);
    });

    test('compares versions correctly', () {
      const older = AppReleaseVersion(0, 1, 0);
      const current = AppReleaseVersion(0, 1, 1);
      const next = AppReleaseVersion(0, 2, 0);
      expect(current > older, isTrue);
      expect(next > current, isTrue);
      expect(older < current, isTrue);
      expect(current.compareTo(current), 0);
    });
  });

  test('prefers the Ion Android APK when several assets exist', () {
    final release = parseForgejoRelease(
      {
        'tag_name': '0.1.1',
        'name': '0.1.1',
        'body': 'mic + archive',
        'draft': false,
        'prerelease': false,
        'published_at': '2026-12-19T00:00:00Z',
        'assets': [
          {
            'name': 'ion-windows.0.1.1.msi',
            'size': 40,
            'browser_download_url': 'https://example.test/ion-windows.0.1.1.msi',
          },
          {
            'name': 'other.apk',
            'size': 10,
            'browser_download_url': 'https://example.test/other.apk',
          },
          {
            'name': 'ion-android.0.1.1.apk',
            'size': 20,
            'browser_download_url': 'https://example.test/ion-android.0.1.1.apk',
          },
        ],
      },
      preferredNameTokens: const ['ion-android', 'android', 'app-release'],
      fileExtension: '.apk',
    );
    expect(release, isNotNull);
    expect(release!.asset.name, 'ion-android.0.1.1.apk');
    expect(release.version, const AppReleaseVersion(0, 1, 1));
  });

  test('ignores draft releases', () {
    expect(
      parseForgejoRelease(
        {
          'tag_name': '0.1.1',
          'draft': true,
          'prerelease': false,
          'assets': [
            {
              'name': 'ion-android.0.1.1.apk',
              'size': 1,
              'browser_download_url': 'https://example.test/ion-android.0.1.1.apk',
            },
          ],
        },
        preferredNameTokens: const ['ion-android'],
        fileExtension: '.apk',
      ),
      isNull,
    );
  });
}
