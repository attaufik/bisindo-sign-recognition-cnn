import base64
import io
from pathlib import Path
import numpy as np
from PIL import Image
from flask import Flask, render_template, request, jsonify

BASE_DIR = Path(__file__).resolve().parent
TFLITE_PATH = BASE_DIR / 'model_bisindo_cnn.tflite'
H5_PATH = BASE_DIR / 'model_bisindo_cnn.h5'

app = Flask(__name__)

class_names = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M',
               'N', 'O', 'P', 'Q', 'R', 'S', 'T', 'U', 'V', 'W', 'X', 'Y', 'Z']

# Gunakan TFLite jika tersedia (ringan untuk hosting PythonAnywhere), fallback ke Keras .h5
use_tflite = False
interpreter = None
input_details = None
output_details = None
model = None

if TFLITE_PATH.exists():
    try:
        from tflite_runtime.interpreter import Interpreter
        interpreter = Interpreter(model_path=str(TFLITE_PATH))
        use_tflite = True
    except ImportError:
        try:
            import tensorflow as tf
            interpreter = tf.lite.Interpreter(model_path=str(TFLITE_PATH))
            use_tflite = True
        except ImportError:
            use_tflite = False

if use_tflite and interpreter is not None:
    interpreter.allocate_tensors()
    input_details = interpreter.get_input_details()
    output_details = interpreter.get_output_details()
else:
    from tensorflow.keras.models import load_model
    from tensorflow.keras.layers import DepthwiseConv2D

    class CompatDepthwiseConv2D(DepthwiseConv2D):
        """Mengabaikan argumen 'groups' dari model Keras 2 saat dimuat di Keras 3."""
        @classmethod
        def from_config(cls, config):
            config.pop('groups', None)
            return super().from_config(config)

    model = load_model(
        str(H5_PATH),
        custom_objects={'DepthwiseConv2D': CompatDepthwiseConv2D},
        compile=False
    )


def preprocess_mobilenetv2(img_rgb: np.ndarray) -> np.ndarray:
    """Normalisasi MobileNetV2: [0, 255] -> [-1, 1] tanpa bergantung pada paket TF penuh."""
    return (img_rgb.astype(np.float32) / 127.5) - 1.0


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/predict_snapshot', methods=['POST'])
def predict_snapshot():
    try:
        data = request.json['image']
        encoded_data = data.split(',', 1)[1] if ',' in data else data

        img_bytes = base64.b64decode(encoded_data)
        img = Image.open(io.BytesIO(img_bytes)).convert('RGB')
        img_resized = img.resize((224, 224), Image.BILINEAR)
        img_preprocessed = preprocess_mobilenetv2(np.asarray(img_resized))
        img_input = np.expand_dims(img_preprocessed, axis=0)

        if use_tflite:
            interpreter.set_tensor(input_details[0]['index'], img_input)
            interpreter.invoke()
            prediksi = interpreter.get_tensor(output_details[0]['index'])
        else:
            prediksi = model.predict(img_input, verbose=0)

        index_kelas = int(np.argmax(prediksi))
        akurasi = float(np.max(prediksi) * 100)

        return jsonify({
            'huruf': class_names[index_kelas],
            'akurasi': f"{akurasi:.2f}"
        })
    except Exception as e:
        return jsonify({'error': str(e)})


if __name__ == '__main__':
    app.run(debug=True)
