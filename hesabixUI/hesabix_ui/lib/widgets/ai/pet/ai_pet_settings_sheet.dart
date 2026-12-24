import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import 'ai_pet_controller.dart';
import 'ai_pet_store.dart';

Future<void> showAiPetSettingsSheet({
  required BuildContext context,
  required AiPetController controller,
}) {
  return showModalBottomSheet<void>(
    context: context,
    showDragHandle: true,
    builder: (ctx) {
      return AnimatedBuilder(
        animation: controller,
        builder: (context, _) {
          final t = appL10n();
          final enabled = controller.optedIn;
          return SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(20, 4, 20, 24),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text(
                    t.aiPetSettingsTitle,
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  const SizedBox(height: 4),
                  Text(
                    t.aiPetVisibleHint,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  SwitchListTile(
                    contentPadding: EdgeInsets.zero,
                    title: Text(t.aiPetVisible),
                    value: enabled,
                    onChanged: controller.systemEnabled
                        ? (v) => controller.setVisible(v)
                        : null,
                  ),
                  if (enabled) ...[
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(t.aiPetMiniMode),
                      value: controller.mini,
                      onChanged: (v) => controller.setMini(v),
                    ),
                    const SizedBox(height: 8),
                    Text(t.aiPetSize),
                    Slider(
                      min: AiPetStore.minSize,
                      max: AiPetStore.maxSize,
                      value: controller.size.clamp(
                        AiPetStore.minSize,
                        AiPetStore.maxSize,
                      ),
                      onChanged: (v) => controller.setSize(v),
                    ),
                    Align(
                      alignment: AlignmentDirectional.centerStart,
                      child: TextButton.icon(
                        onPressed: controller.resetPosition,
                        icon: const Icon(Icons.my_location_outlined, size: 18),
                        label: Text(t.aiPetResetPosition),
                      ),
                    ),
                    Text(
                      t.aiPetTapHint,
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                  ],
                ],
              ),
            ),
          );
        },
      );
    },
  );
}
