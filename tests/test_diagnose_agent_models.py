"""El diagnóstico distingue aciertos, abstenciones y errores de margen alto."""
from src.models.diagnose_agent_models import score


def test_high_margin_wrong_prediction_is_not_reported_as_success(monkeypatch):
    predictions = {
        'delivery': {'label': 'Soporte TI', 'probabilities': {'Soporte TI': .8, 'Logística': .2},
                     'recognized_features': 3},
        'invoice': {'label': 'Finanzas', 'probabilities': {'Finanzas': .52, 'Ventas': .48},
                    'recognized_features': 2},
        'unknown': {'label': None, 'probabilities': {}, 'recognized_features': 0},
    }
    monkeypatch.setattr('src.models.diagnose_agent_models.predict_message',
                        lambda model, text: predictions[text])
    result = score(None, [{'text': 'delivery', 'department': 'Logística'},
                          {'text': 'invoice', 'department': 'Finanzas'},
                          {'text': 'unknown', 'department': 'Soporte TI'}])
    assert result['records'] == 3
    assert result['correct'] == 1
    assert result['margin_diagnostic']['passing'] == 1
    assert result['margin_diagnostic']['wrong_despite_passing'] == 1
    assert result['per_class']['Logística']['recall'] == 0
    assert result['per_class']['Finanzas']['recall'] == 1
    assert result['per_class']['Soporte TI']['support'] == 1
    assert result['results'][2]['predicted'] is None
