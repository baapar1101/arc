import 'package:flutter/material.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

import 'ai_pet_controller.dart';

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
          return Padding(
            padding: const EdgeInsets.fromLTRB(20, 4, 20, 24),
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(
                  t.aiPetSettingsTitle,
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t.aiPetVisible),
                  value: controller.visible,
                  onChanged: (v) => controller.setVisible(v),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(t.aiPetMiniMode),
                  value: controller.mini,
                  onChanged: (v) => controller.setMini(v),
                ),
                const SizedBox(height: 8),
                Text(t.aiPetSize),
                Slider(
                  min: 88,
                  max: 196,
                  value: controller.size,
                  onChanged: (v) => controller.setSize(v),
                ),
              ],
            ),
          );
        },
      );
    },
  );
}
