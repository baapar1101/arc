import 'package:material_ui/material_ui.dart';
import '../../models/workflow_editor_models.dart';
import '../../l10n/app_localizations.dart';
import 'package:hesabix_ui/l10n/app_l10n.dart';

/// Validator برای بررسی صحت workflow
class WorkflowValidator {
  /// اعتبارسنجی workflow
  static List<String> validateWorkflow({
    required List<WorkflowNodeModel> nodes,
    required List<WorkflowConnectionModel> connections,
    BuildContext? context,
    AppLocalizations? l10n,
  }) {
    final errors = <String>[];
    final t = l10n ??
        (context != null
            ? appL10n()
            : lookupAppLocalizations(const Locale('en')));

    final triggerNodes = nodes.where((n) => n.type == WorkflowNodeType.trigger).toList();
    if (triggerNodes.isEmpty) {
      errors.add(t.wfValNeedTrigger);
    }

    for (final node in nodes) {
      if (node.type != WorkflowNodeType.trigger) {
        final hasInput = connections.any((c) => c.targetNodeId == node.id);
        if (!hasInput) {
          errors.add(t.wfValNodeNoInputP0(node.label));
        }
      }
    }

    if (_hasCircularDependency(nodes, connections)) {
      errors.add(t.wfValCircularDependency);
    }

    final connectedNodeIds = <String>{};
    for (final conn in connections) {
      connectedNodeIds.add(conn.sourceNodeId);
      connectedNodeIds.add(conn.targetNodeId);
    }

    for (final node in nodes) {
      if (node.type != WorkflowNodeType.trigger && !connectedNodeIds.contains(node.id)) {
        errors.add(t.wfValNodeNotConnectedP0(node.label));
      }
    }

    for (final trigger in triggerNodes) {
      final hasOutput = connections.any((c) => c.sourceNodeId == trigger.id);
      if (!hasOutput) {
        errors.add(t.wfValTriggerNoOutputP0(trigger.label));
      }
    }

    for (final node in nodes) {
      if (node.label.trim().isEmpty) {
        errors.add(t.wfValNodeNeedsNameP0(node.id));
      }
    }

    final connectionKeys = <String>{};
    for (final conn in connections) {
      final key = '${conn.sourceNodeId}_${conn.targetNodeId}';
      if (connectionKeys.contains(key)) {
        errors.add(t.wfValDuplicateConnection);
      }
      connectionKeys.add(key);
    }

    return errors;
  }

  /// بررسی وجود circular dependency
  static bool _hasCircularDependency(
    List<WorkflowNodeModel> nodes,
    List<WorkflowConnectionModel> connections,
  ) {
    final graph = <String, List<String>>{};
    for (final conn in connections) {
      graph.putIfAbsent(conn.sourceNodeId, () => []).add(conn.targetNodeId);
    }

    final visited = <String>{};
    final recStack = <String>{};

    for (final node in nodes) {
      if (!visited.contains(node.id)) {
        if (_hasCycleDFS(node.id, graph, visited, recStack)) {
          return true;
        }
      }
    }

    return false;
  }

  /// DFS helper برای تشخیص cycle
  static bool _hasCycleDFS(
    String nodeId,
    Map<String, List<String>> graph,
    Set<String> visited,
    Set<String> recStack,
  ) {
    visited.add(nodeId);
    recStack.add(nodeId);

    final neighbors = graph[nodeId] ?? [];
    for (final neighbor in neighbors) {
      if (!visited.contains(neighbor)) {
        if (_hasCycleDFS(neighbor, graph, visited, recStack)) {
          return true;
        }
      } else if (recStack.contains(neighbor)) {
        return true;
      }
    }

    recStack.remove(nodeId);
    return false;
  }

  /// بررسی اینکه workflow قابل اجرا است یا نه
  static bool isWorkflowExecutable({
    required List<WorkflowNodeModel> nodes,
    required List<WorkflowConnectionModel> connections,
  }) {
    final errors = validateWorkflow(nodes: nodes, connections: connections);
    return errors.isEmpty;
  }
}
