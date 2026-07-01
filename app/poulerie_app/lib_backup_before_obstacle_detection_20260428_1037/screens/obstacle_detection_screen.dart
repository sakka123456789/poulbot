import 'dart:io';
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import '../services/api_service.dart';

class ObstacleDetectionScreen extends StatefulWidget {
  const ObstacleDetectionScreen({super.key});

  @override
  State<ObstacleDetectionScreen> createState() => _ObstacleDetectionScreenState();
}

class _ObstacleDetectionScreenState extends State<ObstacleDetectionScreen> {
  bool _isLoading = false;
  Map<String, dynamic>? _result;
  File? _selectedImage;
  bool _apiOnline = false;
  
  @override
  void initState() {
    super.initState();
    _checkApi();
  }
  
  Future<void> _checkApi() async {
    final health = await ApiService.checkHealth();
    setState(() {
      _apiOnline = health != null;
    });
  }
  
  Future<void> _pickAndAnalyze({bool fromCamera = true}) async {
    final picker = ImagePicker();
    final pickedFile = await picker.pickImage(
      source: fromCamera ? ImageSource.camera : ImageSource.gallery,
      maxWidth: 1280,
    );
    
    if (pickedFile == null) return;
    
    setState(() {
      _selectedImage = File(pickedFile.path);
      _isLoading = true;
      _result = null;
    });
    
    final result = await ApiService.detectObstacles(File(pickedFile.path));
    
    setState(() {
      _isLoading = false;
      _result = result;
    });
    
    if (result == null) {
      _showError('Detection failed. Check API connection.');
    }
  }
  
  void _showError(String message) {
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(message), backgroundColor: Colors.red),
    );
  }
  
  Color _getActionColor(String? color) {
    switch (color) {
      case 'green': return Colors.green;
      case 'orange': return Colors.orange;
      case 'red': return Colors.red;
      case 'yellow': return Colors.amber;
      default: return Colors.grey;
    }
  }
  
  IconData _getActionIcon(String? action) {
    switch (action) {
      case 'AVANCER': return Icons.arrow_upward;
      case 'GAUCHE': return Icons.arrow_back;
      case 'DROITE': return Icons.arrow_forward;
      case 'RECULER': return Icons.arrow_downward;
      case 'STOP': return Icons.stop_circle;
      default: return Icons.help_outline;
    }
  }
  
  String _translateAction(String? action) {
    switch (action) {
      case 'AVANCER': return 'MOVE FORWARD';
      case 'GAUCHE': return 'TURN LEFT';
      case 'DROITE': return 'TURN RIGHT';
      case 'RECULER': return 'MOVE BACKWARD';
      case 'STOP': return 'STOP';
      default: return action ?? 'UNKNOWN';
    }
  }
  
  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Row(
          children: [
            const Icon(Icons.visibility, color: Colors.blue),
            const SizedBox(width: 8),
            const Text('Obstacle Detection'),
            const Spacer(),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              decoration: BoxDecoration(
                color: _apiOnline ? Colors.green : Colors.red,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(
                    _apiOnline ? Icons.check_circle : Icons.error,
                    color: Colors.white,
                    size: 14,
                  ),
                  const SizedBox(width: 4),
                  Text(
                    _apiOnline ? 'API OK' : 'API OFF',
                    style: const TextStyle(color: Colors.white, fontSize: 12),
                  ),
                ],
              ),
            ),
          ],
        ),
        backgroundColor: Colors.indigo[50],
      ),
      body: SingleChildScrollView(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // Information card
            Card(
              elevation: 2,
              color: Colors.blue[50],
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Row(
                  children: [
                    Icon(Icons.info_outline, color: Colors.blue[700]),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        'Hybrid AI: YOLOv11 (precise) + Claude Vision (contextual)',
                        style: TextStyle(color: Colors.blue[700], fontSize: 12),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            
            const SizedBox(height: 16),
            
            // Action buttons
            Card(
              elevation: 2,
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  children: [
                    const Text(
                      'Capture Image to Analyze',
                      style: TextStyle(fontSize: 16, fontWeight: FontWeight.bold),
                    ),
                    const SizedBox(height: 12),
                    Row(
                      children: [
                        Expanded(
                          child: ElevatedButton.icon(
                            onPressed: _isLoading ? null : () => _pickAndAnalyze(fromCamera: true),
                            icon: const Icon(Icons.camera_alt, size: 20),
                            label: const Padding(
                              padding: EdgeInsets.symmetric(vertical: 12),
                              child: Text('Camera'),
                            ),
                            style: ElevatedButton.styleFrom(
                              backgroundColor: Colors.indigo,
                              foregroundColor: Colors.white,
                            ),
                          ),
                        ),
                        const SizedBox(width: 8),
                        Expanded(
                          child: ElevatedButton.icon(
                            onPressed: _isLoading ? null : () => _pickAndAnalyze(fromCamera: false),
                            icon: const Icon(Icons.photo_library, size: 20),
                            label: const Padding(
                              padding: EdgeInsets.symmetric(vertical: 12),
                              child: Text('Gallery'),
                            ),
                            style: ElevatedButton.styleFrom(
                              backgroundColor: Colors.deepPurple,
                              foregroundColor: Colors.white,
                            ),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            ),
            
            const SizedBox(height: 16),
            
            // Selected image
            if (_selectedImage != null)
              ClipRRect(
                borderRadius: BorderRadius.circular(12),
                child: Image.file(
                  _selectedImage!,
                  height: 250,
                  width: double.infinity,
                  fit: BoxFit.cover,
                ),
              ),
            
            // Loading
            if (_isLoading)
              const Padding(
                padding: EdgeInsets.all(32),
                child: Column(
                  children: [
                    CircularProgressIndicator(),
                    SizedBox(height: 16),
                    Text(
                      'Analyzing image (YOLO + Claude)...',
                      style: TextStyle(fontStyle: FontStyle.italic),
                    ),
                    SizedBox(height: 8),
                    Text(
                      'This takes 3-5 seconds',
                      style: TextStyle(fontSize: 12, color: Colors.grey),
                    ),
                  ],
                ),
              ),
            
            // Results
            if (_result != null) ...[
              const SizedBox(height: 16),
              
              // Robot decision card
              Card(
                elevation: 4,
                color: _getActionColor(_result!['action_color']),
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Column(
                    children: [
                      const Text(
                        'ROBOT DECISION',
                        style: TextStyle(
                          fontSize: 14,
                          color: Colors.white,
                          letterSpacing: 2,
                          fontWeight: FontWeight.bold,
                        ),
                      ),
                      const SizedBox(height: 8),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          Icon(
                            _getActionIcon(_result!['action']),
                            color: Colors.white,
                            size: 48,
                          ),
                          const SizedBox(width: 12),
                          Flexible(
                            child: Text(
                              _translateAction(_result!['action']),
                              style: const TextStyle(
                                fontSize: 24,
                                fontWeight: FontWeight.bold,
                                color: Colors.white,
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 12),
                      Text(
                        _result!['explication'] ?? '',
                        textAlign: TextAlign.center,
                        style: const TextStyle(
                          color: Colors.white,
                          fontStyle: FontStyle.italic,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
              
              const SizedBox(height: 12),
              
              // Stats row
              Row(
                children: [
                  Expanded(child: _buildStatCard(
                    'YOLO',
                    '${_result!['nb_yolo']}',
                    Colors.blue,
                    Icons.center_focus_strong,
                  )),
                  const SizedBox(width: 8),
                  Expanded(child: _buildStatCard(
                    'Claude',
                    '${_result!['nb_claude']}',
                    Colors.green,
                    Icons.psychology,
                  )),
                  const SizedBox(width: 8),
                  Expanded(child: _buildStatCard(
                    'Total',
                    '${_result!['total_obstacles']}',
                    Colors.purple,
                    Icons.list,
                  )),
                ],
              ),
              
              const SizedBox(height: 16),
              
              // YOLO detections
              if ((_result!['yolo_detections'] as List).isNotEmpty) ...[
                _buildSectionTitle('YOLO Detections (precise)', Colors.blue),
                ...(_result!['yolo_detections'] as List).map((obj) => Card(
                  child: ListTile(
                    leading: const Icon(Icons.center_focus_strong, color: Colors.blue),
                    title: Text(obj['nom']),
                    subtitle: Text('Position: ${obj['position']} | Distance: ${obj['distance']}'),
                    trailing: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                      decoration: BoxDecoration(
                        color: Colors.blue,
                        borderRadius: BorderRadius.circular(8),
                      ),
                      child: Text(
                        '${(obj['confiance'] * 100).toInt()}%',
                        style: const TextStyle(color: Colors.white, fontWeight: FontWeight.bold),
                      ),
                    ),
                  ),
                )).toList(),
              ],
              
              // Claude detections
              if ((_result!['claude_detections'] as List).isNotEmpty) ...[
                const SizedBox(height: 8),
                _buildSectionTitle('Claude Detections (contextual)', Colors.green),
                ...(_result!['claude_detections'] as List).map((obs) => Card(
                  child: ListTile(
                    leading: const Icon(Icons.psychology, color: Colors.green),
                    title: Text('${obs['nombre']}x ${obs['nom']}'),
                    subtitle: Text('Position: ${obs['position']} | Distance: ${obs['distance']}'),
                  ),
                )).toList(),
              ],
            ],
          ],
        ),
      ),
    );
  }
  
  Widget _buildStatCard(String title, String value, Color color, IconData icon) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          children: [
            Icon(icon, color: color, size: 28),
            const SizedBox(height: 4),
            Text(value, style: TextStyle(
              fontSize: 24,
              fontWeight: FontWeight.bold,
              color: color,
            )),
            Text(title, style: const TextStyle(fontSize: 12)),
          ],
        ),
      ),
    );
  }
  
  Widget _buildSectionTitle(String title, Color color) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 8),
      child: Row(
        children: [
          Container(width: 4, height: 24, color: color),
          const SizedBox(width: 8),
          Text(title, style: TextStyle(
            fontSize: 16,
            fontWeight: FontWeight.bold,
            color: color,
          )),
        ],
      ),
    );
  }
}
