HelioWise ☀️
AI-powered solar energy forecasting and monitoring platform.

HelioWise helps solar-energy owners understand expected energy generation, monitor system performance, and identify unusual generation patterns through data-driven forecasts and analytics. The project is designed as a mobile-first platform, with a backend and machine-learning pipeline supporting its forecasting capabilities.
Project status: Development / demo pilot. The current pilot uses synthetic and prepared datasets. Live hardware integrations and production deployment are future development goals.

✨ Features
- Solar generation forecasting: Machine-learning models estimate solar power generation.
- Performance insights: Compare forecasted generation with measured or simulated data when available.
- Anomaly detection: Identify unusual patterns in generation data for further investigation.
- Ramp-event analysis: Explore sudden changes in solar output.
- Forecast uncertainty: Provide prediction intervals alongside point forecasts.
- Mobile-first experience: Android application built using Expo and React Native.
- API-driven architecture: Backend services provide a foundation for app integration.
🧠 Machine-learning pilot
The initial forecasting experiments use a prepared dataset for pilot solar installations. The dataset covers 1 January 2024 through 31 December 2025, at 15-minute intervals.
Experiment	Pilot result
Forecasting model	XGBoost
Mean Absolute Error (MAE)	0.0302 kW
R²	0.9980
Conformal interval nominal coverage	90%
Observed interval coverage	95.98%
Anomaly-analysis outliers	65 (3.01%)
Ramp-event PR-AUC	0.7574


These are experimental results from the pilot dataset, not guarantees of performance on real-world installations. Metrics should be revalidated using representative, independently collected operational data before deployment.
🏗️ Architecture
```mermaid
flowchart TD
    A[Weather and solar data] --> B[Data processing and features]
    B --> C[ML forecasting pipeline]
    C --> D[Forecast and analytics]
    D --> E[Backend API]
    E --> F[HelioWise Android app]
    B --> G[Anomaly and ramp analysis]
    G --> D
```
Planned / developing stack
- Mobile: React Native, Expo, Expo Router
- Backend: Python, FastAPI
- Machine learning: XGBoost and Python ML/data tooling
- Database: PostgreSQL
- Authentication: JWT-based authentication planned/integration work
- Data inputs: Prepared pilot datasets; weather-data and real-system integrations are planned
📱 Application
HelioWise is being developed as an Android application. The mobile app is intended to provide solar-generation forecasts and related monitoring insights in an accessible interface.

Built as a collaborative project by the HelioWise team.
📄 License
A license has not yet been specified. All rights remain with the repository owner until a license is added.
