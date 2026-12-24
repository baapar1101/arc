import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/widgets/ai/ai_chat_dialog.dart';
import 'package:hesabix_ui/widgets/ai/desktop/ai_chat_host.dart';

class AiChatHostOverlay extends StatelessWidget {
  final int businessId;
  final AuthStore authStore;
  final CalendarController? calendarController;

  const AiChatHostOverlay({
    super.key,
    required this.businessId,
    required this.authStore,
    this.calendarController,
  });

  @override
  Widget build(BuildContext context) {
    final host = AiChatHostController.instance;
    return AnimatedBuilder(
      animation: host,
      builder: (context, _) {
        if (!host.mountedChat) return const SizedBox.shrink();
        final pres = host.presentation;
        final docked = pres == AiChatHostPresentation.docked;
        final hidden = pres == AiChatHostPresentation.hidden;
        final overlay = pres == AiChatHostPresentation.overlay;
        final scheme = Theme.of(context).colorScheme;
        final chat = AIChatDialog(
          key: host.chatSessionKey,
          businessId: businessId,
          authStore: authStore,
          calendarController: calendarController,
          embeddedInShell: true,
          hostedInShell: true,
          initialSessionId: host.openSessionId,
          initialPrompt: host.openPrompt,
          autoSendInitialPrompt: host.autoSendPrompt,
          initialModelCode: host.openModelCode,
        );

        // یک Positioned ثابت تا State چت با عوض شدن حالت dispose نشود.
        return Positioned.directional(
          textDirection: Directionality.of(context),
          start: docked ? null : (overlay || hidden ? 0 : host.sidebarExtent),
          end: docked ? 12 : 0,
          top: docked ? 52 : 0,
          bottom: docked ? 96 : 0,
          width: docked ? 380 : null,
          child: Offstage(
            offstage: hidden,
            child: TickerMode(
              enabled: true,
              child: IgnorePointer(
                ignoring: hidden,
                child: Material(
                  elevation: docked ? 10 : 0,
                  borderRadius: docked
                      ? BorderRadius.circular(16)
                      : BorderRadius.zero,
                  clipBehavior: Clip.antiAlias,
                  color: scheme.surface,
                  child: chat,
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}
