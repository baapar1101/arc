import 'package:material_ui/material_ui.dart';
import 'package:hesabix_ui/core/auth_store.dart';
import 'package:hesabix_ui/core/calendar_controller.dart';
import 'package:hesabix_ui/widgets/ai/ai_chat_dialog.dart';
import 'package:hesabix_ui/widgets/ai/desktop/ai_chat_host.dart';

/// صفحهٔ دائمی دستیار هوشمند در پنل کسب‌وکار.
class AIChatPage extends StatefulWidget {
  final int businessId;
  final AuthStore authStore;
  final CalendarController? calendarController;
  final int? initialSessionId;

  const AIChatPage({
    super.key,
    required this.businessId,
    required this.authStore,
    this.calendarController,
    this.initialSessionId,
  });

  @override
  State<AIChatPage> createState() => _AIChatPageState();
}

class _AIChatPageState extends State<AIChatPage> {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      final host = AiChatHostController.instance;
      if (!host.shellAttached) return;
      if (host.mountedChat && !host.busyKeepAlive) {
        final incoming = widget.initialSessionId;
        if (incoming != null && incoming != host.openSessionId) {
          host.open(sessionId: incoming);
        } else {
          host.expandPage();
        }
      } else {
        host.open(sessionId: widget.initialSessionId);
      }
    });
  }

  @override
  void dispose() {
    final host = AiChatHostController.instance;
    if (host.shellAttached) {
      host.leavePageSurface();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (AiChatHostController.instance.shellAttached) {
      return const SizedBox.expand();
    }
    return AIChatDialog(
      businessId: widget.businessId,
      authStore: widget.authStore,
      calendarController: widget.calendarController,
      embeddedInShell: true,
      initialSessionId: widget.initialSessionId,
    );
  }
}
