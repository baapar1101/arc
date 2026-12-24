import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';
import 'package:permission_handler/permission_handler.dart';

import '../config/brand_config.dart';
import '../core/android_notification_keepalive_platform.dart';
import '../core/android_notification_prefs.dart';
import '../core/calendar_controller.dart';
import '../services/android_notification_keepalive/android_notification_keepalive_service.dart';
import '../services/in_app_notifications_hub.dart';
import '../utils/snackbar_helper.dart';

/// Android-only controls for system tray personalization + background keep-alive.
class AndroidSystemNotificationSettingsSection extends StatefulWidget {
  const AndroidSystemNotificationSettingsSection({
    super.key,
    required this.enabled,
    required this.calendarController,
  });

  final bool enabled;
  final CalendarController calendarController;

  @override
  State<AndroidSystemNotificationSettingsSection> createState() =>
      _AndroidSystemNotificationSettingsSectionState();
}

class _AndroidSystemNotificationSettingsSectionState extends State<AndroidSystemNotificationSettingsSection> {
  bool _loading = true;
  bool _keepAlive = false;
  bool _keepAliveRunning = false;
  int _accent = AndroidNotificationPrefs.defaultAccentColor;
  String _dateStyle = 'both';
  bool _showTime = true;
  bool _showEventLabel = true;
  bool _showAppBrand = true;
  bool _led = true;
  bool _vibrate = true;
  bool _busy = false;

  static const _swatches = <int>[
    0xFF0F4C81, // classic blue
    0xFF00A8BD, // turquoise sea
    0xFF0F766E, // emerald forest
    0xFFB45309, // warm copper
    0xFF2E7D32, // green
    0xFFC62828, // red
    0xFFEF6C00, // orange
    0xFF455A64, // blue grey
  ];

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    if (!supportsAndroidNotificationKeepAlive) {
      setState(() => _loading = false);
      return;
    }
    final snap = await AndroidNotificationPrefs.snapshot();
    final running = await createAndroidNotificationKeepAliveService().isRunning();
    if (!mounted) return;
    setState(() {
      _keepAlive = snap['keepAliveEnabled'] == true;
      _accent = snap['accentColor'] as int? ?? AndroidNotificationPrefs.defaultAccentColor;
      _dateStyle = '${snap['dateStyle'] ?? 'both'}';
      _showTime = snap['showTime'] != false;
      _showEventLabel = snap['showEventLabel'] != false;
      _showAppBrand = snap['showAppBrand'] != false;
      _led = snap['ledEnabled'] != false;
      _vibrate = snap['vibrate'] != false;
      _keepAliveRunning = running;
      _loading = false;
    });
  }

  Future<void> _setKeepAlive(bool value) async {
    setState(() {
      _busy = true;
      _keepAlive = value;
    });
    await AndroidNotificationPrefs.setKeepAliveEnabled(value);
    InAppNotificationsHub.instance.setAppIsJalali(widget.calendarController.isJalali);
    await InAppNotificationsHub.instance.reloadDeliveryMode();
    final running = await createAndroidNotificationKeepAliveService().isRunning();
    if (!mounted) return;
    setState(() {
      _keepAliveRunning = running;
      _busy = false;
    });
    if (value && !running && mounted) {
      SnackBarHelper.show(
        context,
        message: appL10n().andNotifTheBackgroundServiceDidNotStart,
      );
    }
  }

  Future<void> _openBatterySettings() async {
    try {
      await Permission.ignoreBatteryOptimizations.request();
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) {
    if (!supportsAndroidNotificationKeepAlive) {
      return const SizedBox.shrink();
    }
    if (!widget.enabled) {
      return const SizedBox.shrink();
    }
    if (_loading) {
      return const Padding(
        padding: EdgeInsets.symmetric(vertical: 12),
        child: Center(child: SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2))),
      );
    }

    final theme = Theme.of(context);
    final cs = theme.colorScheme;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SizedBox(height: 16),
        const Divider(),
        const SizedBox(height: 8),
        Text(
          appL10n().andNotifAndroidSystemNotification,
          style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700),
        ),
        const SizedBox(height: 4),
        Text(
          BrandConfig.rebrand(
            appL10n().andNotifCustomizeIncomingNotificationsAndThePersistent,
          ),
          style: theme.textTheme.bodySmall?.copyWith(color: cs.onSurfaceVariant),
        ),
        const SizedBox(height: 12),
        SwitchListTile.adaptive(
          contentPadding: EdgeInsets.zero,
          title: Text(appL10n().andNotifReceiveNotificationsInTheBackground),
          subtitle: Text(
            _keepAlive
                ? (_keepAliveRunning
                    ? appL10n().andNotifTheServiceIsActiveALow
                    : appL10n().andNotifEnabledStartingTheService)
                : appL10n().andNotifTurningThisOnKeepsTheNotification,
          ),
          value: _keepAlive,
          onChanged: _busy ? null : _setKeepAlive,
        ),
        if (_keepAlive) ...[
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: TextButton.icon(
              onPressed: _openBatterySettings,
              icon: const Icon(Icons.battery_saver_outlined, size: 18),
              label: Text(appL10n().andNotifUnrestrictedBatteryPermission),
            ),
          ),
        ],
        const SizedBox(height: 8),
        Text(appL10n().andNotifNotificationAccentColor, style: theme.textTheme.labelLarge),
        const SizedBox(height: 8),
        Wrap(
          spacing: 10,
          runSpacing: 10,
          children: [
            for (final c in _swatches)
              InkWell(
                onTap: () async {
                  setState(() => _accent = c);
                  await AndroidNotificationPrefs.setAccentColor(c);
                  await _refreshKeepAliveStatus();
                },
                borderRadius: BorderRadius.circular(20),
                child: Container(
                  width: 34,
                  height: 34,
                  decoration: BoxDecoration(
                    color: Color(c),
                    shape: BoxShape.circle,
                    border: Border.all(
                      color: _accent == c ? cs.onSurface : Colors.transparent,
                      width: 2.5,
                    ),
                  ),
                  child: _accent == c ? const Icon(Icons.check, size: 16, color: Colors.white) : null,
                ),
              ),
          ],
        ),
        const SizedBox(height: 16),
        Text(
          appL10n().andNotifNotificationContentIncomingAndPersistent,
          style: theme.textTheme.labelLarge,
        ),
        const SizedBox(height: 8),
        DropdownButtonFormField<String>(
          value: _dateStyle,
          decoration: InputDecoration(
            labelText: appL10n().andNotifShowDate,
            border: OutlineInputBorder(),
          ),
          items: [
            DropdownMenuItem(value: 'both', child: Text(appL10n().andNotifJalaliAndGregorian)),
            DropdownMenuItem(value: 'jalali', child: Text(appL10n().andNotifJalaliOnly)),
            DropdownMenuItem(value: 'gregorian', child: Text(appL10n().andNotifGregorianOnly)),
            DropdownMenuItem(value: 'app', child: Text(appL10n().andNotifMatchTheAppCalendar)),
            DropdownMenuItem(value: 'none', child: Text(appL10n().andNotifNoDate)),
          ],
          onChanged: (v) async {
            if (v == null) return;
            setState(() => _dateStyle = v);
            await AndroidNotificationPrefs.setDateStyle(v);
            await _refreshKeepAliveStatus();
          },
        ),
        SwitchListTile.adaptive(
          contentPadding: EdgeInsets.zero,
          title: Text(appL10n().andNotifShowTime),
          subtitle: Text(appL10n().andNotifOnIncomingNotificationsAndThePersistent),
          value: _showTime,
          onChanged: (v) async {
            setState(() => _showTime = v);
            await AndroidNotificationPrefs.setShowTime(v);
            await _refreshKeepAliveStatus();
          },
        ),
        SwitchListTile.adaptive(
          contentPadding: EdgeInsets.zero,
          title: Text(appL10n().andNotifEventTypeLabelForExampleTicket),
          subtitle: Text(appL10n().andNotifIncomingNotificationsOnly),
          value: _showEventLabel,
          onChanged: (v) async {
            setState(() => _showEventLabel = v);
            await AndroidNotificationPrefs.setShowEventLabel(v);
          },
        ),
        SwitchListTile.adaptive(
          contentPadding: EdgeInsets.zero,
          title: Text(appL10n().andNotifBrandNameP0InTheTitle('${BrandConfig.displayName()}')),
          value: _showAppBrand,
          onChanged: (v) async {
            setState(() => _showAppBrand = v);
            await AndroidNotificationPrefs.setShowAppBrand(v);
            await _refreshKeepAliveStatus();
          },
        ),
        SwitchListTile.adaptive(
          contentPadding: EdgeInsets.zero,
          title: Text(appL10n().andNotifNotificationLed),
          value: _led,
          onChanged: (v) async {
            setState(() => _led = v);
            await AndroidNotificationPrefs.setLedEnabled(v);
          },
        ),
        SwitchListTile.adaptive(
          contentPadding: EdgeInsets.zero,
          title: Text(appL10n().andNotifSystemNotificationVibration),
          value: _vibrate,
          onChanged: (v) async {
            setState(() => _vibrate = v);
            await AndroidNotificationPrefs.setVibrate(v);
          },
        ),
        const SizedBox(height: 4),
        Text(
          BrandConfig.rebrand(
            appL10n().andNotifNotificationIconWhiteHesabixSilhouetteIn,
          ),
          style: theme.textTheme.bodySmall?.copyWith(color: cs.onSurfaceVariant),
        ),
      ],
    );
  }

  Future<void> _refreshKeepAliveStatus() async {
    if (!_keepAlive) return;
    await createAndroidNotificationKeepAliveService().refreshStatusNotification(
      appIsJalali: widget.calendarController.isJalali,
    );
  }
}
