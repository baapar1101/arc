import 'package:flutter/widgets.dart';
import 'package:hesabix_ui/l10n/app_localizations.dart';
import '../core/api_client.dart';
import 'ai_mcp_connections_service.dart';

AppLocalizations _svcL10n() {
  final loc = ApiClient.currentLocale;
  if (loc != null) return lookupAppLocalizations(loc);
  return lookupAppLocalizations(const Locale('en'));
}

class SupportMcpConnection {
  final int id;
  final String name;
  final int? userId;
  final String userName;
  final String? userEmail;
  final bool oauth;
  final String clientKind;
  final String clientName;
  final List<String> scopes;
  final bool writeEnabled;
  final int? toolCount;
  final bool unrestrictedTools;
  final String? createdAt;
  final String? expiresAt;
  final String? lastUsedAt;
  final bool revoked;
  final String status;
  final bool canManage;

  const SupportMcpConnection({
    required this.id,
    required this.name,
    required this.userId,
    required this.userName,
    required this.userEmail,
    required this.oauth,
    required this.clientKind,
    required this.clientName,
    required this.scopes,
    required this.writeEnabled,
    required this.toolCount,
    required this.unrestrictedTools,
    required this.createdAt,
    required this.expiresAt,
    required this.lastUsedAt,
    required this.revoked,
    required this.status,
    required this.canManage,
  });

  factory SupportMcpConnection.fromJson(Map<String, dynamic> json) {
    return SupportMcpConnection(
      id: (json['id'] as num).toInt(),
      name: (json['name'] ?? '').toString(),
      userId: (json['user_id'] as num?)?.toInt(),
      userName: (json['user_name'] ?? '').toString(),
      userEmail: json['user_email']?.toString(),
      oauth: json['oauth'] == true,
      clientKind: (json['client_kind'] ?? (json['oauth'] == true ? 'oauth' : 'manual')).toString(),
      clientName: (json['client_name'] ?? '').toString(),
      scopes: (json['scopes'] as List? ?? const []).map((item) => item.toString()).toList(),
      writeEnabled: json['write_enabled'] == true,
      toolCount: (json['tool_count'] as num?)?.toInt(),
      unrestrictedTools: json['unrestricted_tools'] != false,
      createdAt: json['created_at']?.toString(),
      expiresAt: json['expires_at']?.toString(),
      lastUsedAt: json['last_used_at']?.toString(),
      revoked: json['revoked'] == true,
      status: (json['status'] ?? 'active').toString(),
      canManage: json['can_manage'] == true,
    );
  }

  bool get isLive => status == 'active';
}

class SupportMcpCreatedConnection {
  final SupportMcpConnection connection;
  final String token;
  final String serverUrl;

  const SupportMcpCreatedConnection({
    required this.connection,
    required this.token,
    required this.serverUrl,
  });
}

class SupportMcpConnectionsList {
  final List<SupportMcpConnection> items;
  final String serverUrl;

  const SupportMcpConnectionsList({
    required this.items,
    required this.serverUrl,
  });
}

class SupportMcpConnectionsService {
  final ApiClient _api;
  SupportMcpConnectionsService(this._api);

  Map<String, dynamic> _data(dynamic body) {
    if (body is Map<String, dynamic> && body['data'] is Map<String, dynamic>) {
      return Map<String, dynamic>.from(body['data'] as Map);
    }
    if (body is Map<String, dynamic>) return body;
    return <String, dynamic>{};
  }

  Future<SupportMcpConnectionsList> listConnections() async {
    final res = await _api.get<Map<String, dynamic>>('/api/v1/ai/mcp/support/connections');
    final data = _data(res.data);
    final items = (data['items'] as List? ?? const [])
        .whereType<Map>()
        .map((item) => SupportMcpConnection.fromJson(Map<String, dynamic>.from(item)))
        .toList();
    return SupportMcpConnectionsList(
      items: items,
      serverUrl: (data['server_url'] ?? '').toString(),
    );
  }

  Future<SupportMcpCreatedConnection> createConnection({String? name}) async {
    final res = await _api.post<Map<String, dynamic>>(
      '/api/v1/ai/mcp/support/connections',
      data: {'name': name ?? _svcL10n().mcpDefaultSupportConnectionName},
    );
    final data = _data(res.data);
    return SupportMcpCreatedConnection(
      connection: SupportMcpConnection.fromJson(data),
      token: (data['token'] ?? '').toString(),
      serverUrl: (data['server_url'] ?? '').toString(),
    );
  }

  Future<void> revoke({required int connectionId}) async {
    await _api.delete<Map<String, dynamic>>(
      '/api/v1/ai/mcp/support/connections/$connectionId',
    );
  }

  Future<int> revokeAll() async {
    final res = await _api.post<Map<String, dynamic>>(
      '/api/v1/ai/mcp/support/connections/revoke-all',
    );
    final data = _data(res.data);
    return (data['count'] as num?)?.toInt() ?? 0;
  }

  Future<AiMcpConnectionCatalog> getCatalog({required int connectionId}) async {
    final res = await _api.get<Map<String, dynamic>>(
      '/api/v1/ai/mcp/support/connections/$connectionId/catalog',
    );
    return AiMcpConnectionCatalog.fromJson(_data(res.data));
  }

  Future<void> updatePermissions({
    required int connectionId,
    required List<String> toolPermissions,
    required bool enableWrites,
    required bool unrestrictedTools,
  }) async {
    await _api.patch<Map<String, dynamic>>(
      '/api/v1/ai/mcp/support/connections/$connectionId',
      data: {
        'tool_permissions': toolPermissions,
        'enable_writes': enableWrites,
        'unrestricted_tools': unrestrictedTools,
      },
    );
  }
}
