import 'dart:typed_data';

import 'package:camera/camera.dart';
import 'package:file_picker/file_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import '../../core/auth_store.dart';
import '../../services/user_avatar_api.dart';
import '../../utils/error_extractor.dart';
import '../../utils/snackbar_helper.dart';
import '../../widgets/product/product_photo_capture_dialog.dart';
import '../../widgets/user_avatar.dart';
import '../../widgets/user_avatar_crop_dialog.dart';

class UserAvatarPage extends StatefulWidget {
  const UserAvatarPage({super.key, required this.authStore});

  final AuthStore authStore;

  @override
  State<UserAvatarPage> createState() => _UserAvatarPageState();
}

class _UserAvatarPageState extends State<UserAvatarPage> {
  final UserAvatarApi _api = UserAvatarApi();
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    widget.authStore.addListener(_onAuth);
    if (widget.authStore.avatarBytes == null) {
      widget.authStore.refreshAvatar();
    }
  }

  @override
  void dispose() {
    widget.authStore.removeListener(_onAuth);
    super.dispose();
  }

  void _onAuth() {
    if (mounted) setState(() {});
  }

  Future<void> _openSourceSheet() async {
    if (_busy) return;
    final t = appL10n();
    final hasPhoto = widget.authStore.avatarBytes != null;
    final choice = await showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
      builder: (context) {
        return SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              ListTile(
                leading: const Icon(Icons.photo_library_outlined),
                title: Text(t.avatarChooseGallery),
                onTap: () => Navigator.pop(context, 'gallery'),
              ),
              ListTile(
                leading: const Icon(Icons.photo_camera_outlined),
                title: Text(t.avatarTakePhoto),
                onTap: () => Navigator.pop(context, 'camera'),
              ),
              if (hasPhoto)
                ListTile(
                  leading: Icon(
                    Icons.delete_outline,
                    color: Theme.of(context).colorScheme.error,
                  ),
                  title: Text(
                    t.avatarRemovePhoto,
                    style: TextStyle(color: Theme.of(context).colorScheme.error),
                  ),
                  onTap: () => Navigator.pop(context, 'remove'),
                ),
              const SizedBox(height: 8),
            ],
          ),
        );
      },
    );
    if (!mounted || choice == null) return;
    if (choice == 'gallery') {
      await _pickGallery();
    } else if (choice == 'camera') {
      await _takePhoto();
    } else if (choice == 'remove') {
      await _removePhoto();
    }
  }

  Future<void> _pickGallery() async {
    final res = await FilePicker.platform.pickFiles(
      type: FileType.image,
      withData: true,
    );
    final file = res?.files.isNotEmpty == true ? res!.files.first : null;
    final bytes = file?.bytes;
    if (bytes == null || bytes.isEmpty) return;
    await _cropAndUpload(bytes);
  }

  Future<void> _takePhoto() async {
    try {
      final cameras = await availableCameras();
      if (cameras.isEmpty) {
        if (mounted) {
          SnackBarHelper.showError(
            context,
            message: appL10n().avatarCameraUnavailable,
          );
        }
        return;
      }
    } catch (_) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: appL10n().avatarCameraUnavailable,
        );
      }
      return;
    }
    if (!mounted) return;
    final captured = await showDialog<CapturedProductPhoto>(
      context: context,
      builder: (context) => ProductPhotoCaptureDialog(
        title: appL10n().avatarTakePhoto,
      ),
    );
    if (captured == null) return;
    await _cropAndUpload(captured.bytes);
  }

  Future<void> _cropAndUpload(Uint8List bytes) async {
    final cropped = await showUserAvatarCropDialog(context, bytes);
    if (cropped == null || cropped.isEmpty || !mounted) return;
    setState(() => _busy = true);
    try {
      await _api.upload(cropped, filename: 'avatar.png');
      widget.authStore.setAvatarBytes(cropped);
      await widget.authStore.refreshAvatar();
      if (mounted) {
        SnackBarHelper.show(context, message: appL10n().avatarSaved);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: appL10n().avatarUploadError(
            ErrorExtractor.forContext(e, context),
          ),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _removePhoto() async {
    final t = appL10n();
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(t.avatarRemoveConfirmTitle),
        content: Text(t.avatarRemoveConfirmMessage),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(t.cancel),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(t.avatarRemovePhoto),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    setState(() => _busy = true);
    try {
      await _api.delete();
      widget.authStore.setAvatarBytes(null);
      if (mounted) {
        SnackBarHelper.show(context, message: t.avatarRemoved);
      }
    } catch (e) {
      if (mounted) {
        SnackBarHelper.showError(
          context,
          message: ErrorExtractor.forContext(e, context),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = appL10n();
    final theme = Theme.of(context);
    final cs = theme.colorScheme;
    final bytes = widget.authStore.avatarBytes;
    final name = widget.authStore.currentUserName;
    final hasPhoto = bytes != null && bytes.isNotEmpty;

    return Scaffold(
      appBar: AppBar(title: Text(t.avatarPageTitle)),
      body: Center(
        child: ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 420),
          child: Padding(
            padding: const EdgeInsets.all(24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                GestureDetector(
                  onTap: _busy ? null : _openSourceSheet,
                  child: Stack(
                    clipBehavior: Clip.none,
                    children: [
                      UserAvatar(
                        radius: 64,
                        bytes: bytes,
                        backgroundColor: cs.primary.withValues(alpha: 0.12),
                        foregroundColor: cs.primary,
                        fallback: const Icon(Icons.person_outline, size: 56),
                      ),
                      PositionedDirectional(
                        end: 2,
                        bottom: 2,
                        child: Material(
                          color: cs.primary,
                          shape: const CircleBorder(),
                          child: Padding(
                            padding: const EdgeInsets.all(8),
                            child: Icon(
                              Icons.photo_camera,
                              size: 18,
                              color: cs.onPrimary,
                            ),
                          ),
                        ),
                      ),
                    ],
                  ),
                ),
                const SizedBox(height: 16),
                if (name != null && name.isNotEmpty)
                  Text(
                    name,
                    style: theme.textTheme.titleMedium?.copyWith(
                      fontWeight: FontWeight.w700,
                    ),
                  ),
                const SizedBox(height: 8),
                Text(
                  hasPhoto ? t.accountSettingsAvatarDescription : t.avatarNoPhoto,
                  textAlign: TextAlign.center,
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: cs.onSurfaceVariant,
                  ),
                ),
                const SizedBox(height: 24),
                FilledButton.icon(
                  onPressed: _busy ? null : _openSourceSheet,
                  icon: _busy
                      ? const SizedBox(
                          width: 16,
                          height: 16,
                          child: CircularProgressIndicator(strokeWidth: 2),
                        )
                      : const Icon(Icons.add_a_photo_outlined),
                  label: Text(hasPhoto ? t.avatarChangePhoto : t.avatarSetPhoto),
                ),
                if (hasPhoto) ...[
                  const SizedBox(height: 8),
                  TextButton(
                    onPressed: _busy ? null : _removePhoto,
                    child: Text(
                      t.avatarRemovePhoto,
                      style: TextStyle(color: cs.error),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}
