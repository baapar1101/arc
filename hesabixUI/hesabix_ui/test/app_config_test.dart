import 'package:flutter_test/flutter_test.dart';
import 'package:hesabix_ui/config/app_config.dart';

void main() {
  group('AppConfig.resolveApiBaseUrl', () {
    test('uses the explicitly configured API URL', () {
      expect(
        AppConfig.resolveApiBaseUrl(
          configuredValue: ' https://api.example.com ',
          isWebBuild: true,
          currentUri: Uri.parse('http://localhost:8080/sales'),
        ),
        'https://api.example.com',
      );
    });

    test('routes a local web preview to the API development port', () {
      expect(
        AppConfig.resolveApiBaseUrl(
          configuredValue: '',
          isWebBuild: true,
          currentUri: Uri.parse('http://localhost:8080/sales'),
        ),
        'http://localhost:8000',
      );
      expect(
        AppConfig.resolveApiBaseUrl(
          configuredValue: '',
          isWebBuild: true,
          currentUri: Uri.parse('http://127.0.0.1:8080/sales'),
        ),
        'http://127.0.0.1:8000',
      );
      expect(
        AppConfig.resolveApiBaseUrl(
          configuredValue: '',
          isWebBuild: true,
          currentUri: Uri.parse('http://192.168.50.101:8080/business/4952'),
        ),
        'http://192.168.50.101:8000',
      );
    });

    test('uses tamastore backend on Vercel when no API URL is configured', () {
      expect(
        AppConfig.resolveApiBaseUrl(
          configuredValue: '',
          isWebBuild: true,
          currentUri: Uri.parse('https://hesabix-arc.vercel.app/login'),
        ),
        'https://tamastore.ir',
      );
      expect(
        AppConfig.resolveApiBaseUrl(
          configuredValue: '',
          isWebBuild: true,
          currentUri: Uri.parse('https://hesabix-preview-abc.vercel.app/'),
        ),
        'https://tamastore.ir',
      );
    });

    test('keeps the current origin behind a production reverse proxy', () {
      expect(
        AppConfig.resolveApiBaseUrl(
          configuredValue: '',
          isWebBuild: true,
          currentUri: Uri.parse('https://arc.example.com/sales'),
        ),
        'https://arc.example.com',
      );
      expect(
        AppConfig.resolveApiBaseUrl(
          configuredValue: '',
          isWebBuild: true,
          currentUri: Uri.parse('https://arc.example.com:8080/sales'),
        ),
        'https://arc.example.com:8080',
      );
    });

    test('staging requires explicit API and exact UI origin; no production fallback', () {
      const ui='https://staging-ui.example.invalid';
      const api='https://staging-api.example.invalid';
      String resolve(String value,{String current=ui,String approvedUi=ui,bool web=true}) =>
        AppConfig.resolveApiBaseUrl(configuredValue:value,isWebBuild:web,
          currentUri:Uri.parse(current),stagingBuild:true,stagingUiOrigin:approvedUi);
      expect(resolve(api,current:'$ui/login'),api);
      for(final invalid in ['', 'https://tamastore.ir', 'https://x.tamastore.ir',
          'https://arc-api-black.vercel.app','https://arc-api-baapar1101s-projects.vercel.app',
          'http://staging-api.example.invalid', '$api/', '$api?x=1',
          'https://user@staging-api.example.invalid', ui]) {
        expect(()=>resolve(invalid),throwsStateError,reason:invalid);
      }
      expect(()=>resolve(api,current:'https://wrong.example.invalid'),throwsStateError);
      expect(()=>resolve(api,approvedUi:''),throwsStateError);
      expect(()=>resolve(api,web:false),throwsStateError);
    });

    test('uses the local API default outside web builds', () {
      expect(
        AppConfig.resolveApiBaseUrl(
          configuredValue: '',
          isWebBuild: false,
          currentUri: Uri.parse('file:///app'),
        ),
        'http://localhost:8000',
      );
    });
  });
}
