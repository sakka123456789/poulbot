import 'dart:convert';
import 'dart:io';
import 'package:http/http.dart' as http;

/// API service to communicate with PoulBot Detection backend
class ApiService {
  // ⚠️ REPLACE with YOUR PC's IP (shown in API terminal)
  static const String API_URL = 'http://192.168.1.161:5000';
  
  /// Check if API is online
  static Future<Map<String, dynamic>?> checkHealth() async {
    try {
      final response = await http.get(
        Uri.parse('$API_URL/health'),
      ).timeout(const Duration(seconds: 5));
      
      if (response.statusCode == 200) {
        return json.decode(response.body);
      }
      return null;
    } catch (e) {
      print('Health check error: $e');
      return null;
    }
  }
  
  /// Detect obstacles using YOLO + Claude Vision
  static Future<Map<String, dynamic>?> detectObstacles(File image) async {
    try {
      final request = http.MultipartRequest(
        'POST',
        Uri.parse('$API_URL/detect/obstacles'),
      );
      
      request.files.add(
        await http.MultipartFile.fromPath('image', image.path),
      );
      
      final streamedResponse = await request.send().timeout(
        const Duration(seconds: 30),
      );
      final response = await http.Response.fromStream(streamedResponse);
      
      if (response.statusCode == 200) {
        return json.decode(response.body);
      } else {
        print('Obstacle detection error: ${response.statusCode}');
        return null;
      }
    } catch (e) {
      print('Network error: $e');
      return null;
    }
  }
}
