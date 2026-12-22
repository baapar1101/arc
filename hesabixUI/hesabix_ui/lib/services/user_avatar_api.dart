import 'dart:typed_data';

import 'package:dio/dio.dart' as dio;

import '../core/api_client.dart';

class UserAvatarApi {
  UserAvatarApi({ApiClient? apiClient}) : _apiClient = apiClient ?? ApiClient();

  final ApiClient _apiClient;

  Future<Uint8List?> fetch({bool small = true}) async {
    try {
      final res = await _apiClient.get<List<int>>(
        '/api/v1/users/me/avatar',
        query: small ? {'size': 'small'} : null,
        options: dio.Options(responseType: dio.ResponseType.bytes),
      );
      final data = res.data;
      if (data == null || data.isEmpty) return null;
      return Uint8List.fromList(data);
    } catch (_) {
      return null;
    }
  }

  Future<void> upload(Uint8List bytes, {String filename = 'avatar.jpg'}) async {
    final formData = dio.FormData.fromMap({
      'file': dio.MultipartFile.fromBytes(bytes, filename: filename),
    });
    final response = await _apiClient.post<Map<String, dynamic>>(
      '/api/v1/users/me/avatar',
      data: formData,
      options: dio.Options(contentType: 'multipart/form-data'),
    );
    if (response.data == null || response.data!['success'] != true) {
      throw Exception(response.data?['message'] ?? 'avatar upload failed');
    }
  }

  Future<void> delete() async {
    final response = await _apiClient.delete<Map<String, dynamic>>(
      '/api/v1/users/me/avatar',
    );
    if (response.data == null || response.data!['success'] != true) {
      throw Exception(response.data?['message'] ?? 'avatar delete failed');
    }
  }
}
