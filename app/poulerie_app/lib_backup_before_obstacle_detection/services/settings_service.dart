import 'package:shared_preferences/shared_preferences.dart';

class SettingsService {
  static String _vetName          = 'Dr. Smith';
  static String _vetPhone         = '+216 XX XXX XXX';
  static String _vetEmail         = '';
  static String _clientEmail      = '';
  static String _farmName         = 'My Poultry Farm';
  static bool   _emailEnabled     = false;
  static String _emailTime        = '20:00';
  static String _lastEmailSentDate = '';

  static String get vetName           => _vetName;
  static String get vetPhone          => _vetPhone;
  static String get vetEmail          => _vetEmail;
  static String get clientEmail       => _clientEmail;
  static String get farmName          => _farmName;
  static bool   get emailEnabled      => _emailEnabled;
  static String get emailTime         => _emailTime;
  static String get lastEmailSentDate => _lastEmailSentDate;

  static Future<void> load() async {
    final p = await SharedPreferences.getInstance();
    _vetName           = p.getString('vetName')           ?? 'Dr. Smith';
    _vetPhone          = p.getString('vetPhone')          ?? '+216 XX XXX XXX';
    _vetEmail          = p.getString('vetEmail')          ?? '';
    _clientEmail       = p.getString('clientEmail')       ?? '';
    _farmName          = p.getString('farmName')          ?? 'My Poultry Farm';
    _emailEnabled      = p.getBool('emailEnabled')        ?? false;
    _emailTime         = p.getString('emailTime')         ?? '20:00';
    _lastEmailSentDate = p.getString('lastEmailSentDate') ?? '';
  }

  static Future<void> setVetName(String v) async {
    _vetName = v;
    (await SharedPreferences.getInstance()).setString('vetName', v);
  }

  static Future<void> setVetPhone(String v) async {
    _vetPhone = v;
    (await SharedPreferences.getInstance()).setString('vetPhone', v);
  }

  static Future<void> setVetEmail(String v) async {
    _vetEmail = v;
    (await SharedPreferences.getInstance()).setString('vetEmail', v);
  }

  static Future<void> setClientEmail(String v) async {
    _clientEmail = v;
    (await SharedPreferences.getInstance()).setString('clientEmail', v);
  }

  static Future<void> setFarmName(String v) async {
    _farmName = v;
    (await SharedPreferences.getInstance()).setString('farmName', v);
  }

  static Future<void> setEmailEnabled(bool v) async {
    _emailEnabled = v;
    (await SharedPreferences.getInstance()).setBool('emailEnabled', v);
  }

  static Future<void> setEmailTime(String v) async {
    _emailTime = v;
    (await SharedPreferences.getInstance()).setString('emailTime', v);
  }

  static Future<void> setLastEmailSentDate(String date) async {
    _lastEmailSentDate = date;
    (await SharedPreferences.getInstance()).setString('lastEmailSentDate', date);
  }
}
