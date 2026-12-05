import 'edge_softphone_route.dart';

/// UI-side ownership receipt. Neither dispatch nor a timeout is evidence of
/// release. Bind the online identity to the subsequent release receipt.
class EdgeOwnerHandoff {
  EdgeOwnerHandoff({required this.lease,required this.previousSession,
      required this.businessId,required this.pbxId}) {
    if (!EdgeSoftphoneRoute.validUuid(lease) ||
        !EdgeSoftphoneRoute.validUuid(previousSession) || businessId<1 || pbxId<1) {
      throw ArgumentError('Invalid ownership transfer');
    }
  }
  final String lease;
  final String previousSession;
  final int businessId;
  final int pbxId;
  String _state='ending_foreground';
  String? _observerSession;
  bool _returnRequested=false;
  bool _discard=false;
  String get state=>_state;
  bool get returnRequested=>_returnRequested;
  bool get discard=>_discard;

  bool beginObserver() {
    if (_state!='ending_foreground') return false;
    _state='waiting_observer';
    return true;
  }

  void requestReturn({bool discard=false}) {
    _returnRequested=true;
    _discard=_discard || discard;
  }

  bool beginRelease() {
    if (_state!='online' || !_returnRequested) return false;
    _state='releasing';
    return true;
  }

  bool accept(Map<String,dynamic> event) {
    if (event['type']!='softphone_edge_owner_state' ||
        event['lease']!=lease || event['business_id']!=businessId ||
        event['pbx_id']!=pbxId || _state=='unconfirmed' ||
        _state=='released' || _state=='consumed') return false;
    final next=event['state'];
    if (next=='unconfirmed') { fail(); return true; }
    final sid=event['session_id'];
    if (sid is! String || !EdgeSoftphoneRoute.validUuid(sid) ||
        sid==previousSession) return false;
    if (next=='online' && _state=='waiting_observer') {
      _observerSession=sid;
      _state='online';
      return true;
    }
    if (next=='released' && _state=='releasing' && sid==_observerSession) {
      _state='released';
      return true;
    }
    return false;
  }

  /// An invalid route cannot spend the single-use release receipt.
  String? consumeForRegistration(EdgeSoftphoneRoute route) {
    if (route.businessId != businessId || route.pbxId != pbxId) return null;
    return consume();
  }

  String? consume() {
    if (_state!='released' || _discard) return null;
    _state='consumed';
    return _observerSession;
  }

  void fail() {
    if (_state!='consumed') _state='unconfirmed';
  }
}
