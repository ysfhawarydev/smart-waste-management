
import joblib
import pandas as pd
from tensorflow.keras.models import load_model

# Load trained ANN model and preprocessing objects
model = load_model("ann_model.keras")
preprocessor = joblib.load("preprocessor.pkl")
y_scaler = joblib.load("y_scaler.pkl")


# Allowed input values
VALID_AREA_IDS = {
    "A1", "A2", "A3", "A4",
    "A5", "A6", "A7", "A8"
}

VALID_DAY_TYPES = {"Weekday", "Weekend"}


def validate_input(population, area_km2, day_type, area_id):

    if area_id not in VALID_AREA_IDS:
        raise ValueError("area_id must be between A1 and A8.")

    if day_type not in VALID_DAY_TYPES:
        raise ValueError("day_type must be Weekday or Weekend.")

    if population <= 0:
        raise ValueError("Population must be greater than zero.")

    if area_km2 <= 0:
        raise ValueError("Area size must be greater than zero.")


def predict_waste(population, area_km2, day_type, area_id):

    # Validate inputs
    validate_input(population, area_km2, day_type, area_id)

    # Prepare input data
    sample = pd.DataFrame([{
        "population": population,
        "area_km2": area_km2,
        "day_type": day_type,
        "area_id": area_id
    }])

    # Apply preprocessing
    X = preprocessor.transform(sample)

    if hasattr(X, "toarray"):
        X = X.toarray()

    # Predict using ANN
    prediction_scaled = model.predict(X, verbose=0)

    # Convert prediction back to kg
    prediction_kg = y_scaler.inverse_transform(
        prediction_scaled
    ).flatten()[0]

    return float(prediction_kg)
