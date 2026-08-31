# inno-Jam-Petrochemical-polymerization-digitwin

> 🏭 **این مخزن اکنون علاوه بر SRS، یک پیاده‌سازی مرجع کارا نیز دارد.**
> راهنمای اجرا و ساخت: [`PROJECT.md`](PROJECT.md) · معماری: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
>
> - `backend/` — سرویس FastAPI: مدل مکانیستیک واکنش پلیمریزاسیون (ODE)، حسگرهای مجازی PLS،
>   مدل هیبریدی (تصحیح باقیمانده)، بهینه‌سازی نقاط تنظیم (SLSQP)، تشخیص ناهنجاری (Isolation Forest)،
>   شبیه‌ساز داده DCS و حلقهٔ بلادرنگ دوقلو، WebSocket.
> - `frontend/` — داشبورد React (روندها، KPI، توزیع وزن مولکولی، سناریوسازی، بهینه‌سازی).
> - `backend/app/proprietary/` — ماژول **محرمانه / ثبت اختراع** (افشای اختراع `JAM-DT-001`):
>   بهینه‌سازی مسیر گذار گرید با کمینه‌سازی محصول خارج از مشخصات و دیسپچ مشروط به بازهٔ اطمینان.
>   این ماژول به صورت **رمزنگاری‌شده (AES-256-GCM)** ذخیره شده و تنها با کلید `DT_IPVAULT_KEY`
>   برای افراد مجاز قابل بارگذاری است. جزئیات: [`docs/SECURITY_IP_ZONE.md`](docs/SECURITY_IP_ZONE.md)
>   · پیشینهٔ ثبت اختراع: [`docs/PATENT_LANDSCAPE.md`](docs/PATENT_LANDSCAPE.md)

---

# سند نیازمندی‌های نرم‌افزار (SRS)  
## پلتفرم جامع دوقلوی دیجیتال فرآیند (Process Digital Twin)  
### شرکت پتروشیمی جم

| نسخه | تاریخ | توضیحات |
|------|--------|----------|
| 1.0 | 1403/06/09 | تدوین اولیه بر اساس بنچمارک بین‌المللی |

---

## فهرست مطالب
1. مقدمه  
2. شرح کلی سیستم  
3. الزامات عملکردی  
4. الزامات غیرعملکردی  
5. الزامات داده‌ای  
6. الزامات رابط کاربری و API  
7. معماری پیشنهادی  
8. بنچمارک بین‌المللی و درس‌آموخته‌ها  
9. نمونه کدهای سنتتیک  
10. پذیرش و تست  
11. ریسک‌ها  

---

## 1. مقدمه

### 1.1 هدف
هدف از این سند، تعیین نیازمندی‌های نرم‌افزاری برای توسعه **پلتفرم دوقلوی دیجیتال فرآیند پلیمریزاسیون** در مجتمع پتروشیمی جم است. این پلتفرم باید فراتر از حسگرهای مجازی ساده، شبیه‌سازی کامل سینتیک واکنش، انتقال حرارت، هیدرودینامیک راکتور و بهینه‌سازی کیفیت محصول (مانند شاخص مذاب، دانسیته، توزیع وزن مولکولی) را در زمان واقعی فراهم آورد.

### 1.2 دامنه
- واحدهای پلیمریزاسیون HDPE، LLDPE و PP.
- یکپارچه‌سازی با DCS، Historian، LIMS و APC.
- مدل‌سازی هیبریدی (مکانیستیک + یادگیری ماشین).
- داشبوردهای مدیریتی و مهندسی.
- بهینه‌سازی بلادرنگ و سناریوسازی What-if.

### 1.3 تعاریف و اختصارات
| واژه | تعریف |
|------|-------|
| DT | Digital Twin – دوقلوی دیجیتال |
| DCS | Distributed Control System |
| OPC UA | Open Platform Communications Unified Architecture |
| MI | Melt Index – شاخص مذاب |
| MWD | Molecular Weight Distribution |
| RTO | Real-Time Optimization |
| APC | Advanced Process Control |
| FMI/FMU | Functional Mock-up Interface/Unit |
| MLOps | Machine Learning Operations |

### 1.4 مراجع
- ISA-95, ISA-88 (استانداردهای یکپارچه‌سازی سیستم‌های تولید)
- IEC 62443 (امنیت سایبری سیستم‌های کنترل صنعتی)
- ISO 15746 (دوقلوی دیجیتال)
- نمونه‌های بین‌المللی: AVEVA Digital Twin, AspenTech Hybrid Models, Siemens COMOS, Honeywell Forge, SEEQ, Cognite Data Fusion

---

## 2. شرح کلی سیستم

### 2.1 چشم‌انداز محصول
پلتفرمی مقیاس‌پذیر و باز که بتواند:
- داده‌های فرآیندی را با نرخ نمونه‌برداری بالا (تا 1 ثانیه) دریافت کند.
- مدل‌های سینتیکی دقیق راکتور پلیمریزاسیون را اجرا کند.
- با استفاده از داده‌های آزمایشگاهی (LIMS) مدل‌ها را کالیبره کند.
- بهینه‌سازی پارامترهای عملیاتی برای کیفیت هدف را پیشنهاد دهد.
- قابلیت اتصال به سیستم‌های APC/DCS برای اعمال خودکار نقاط تنظیم را داشته باشد.

### 2.2 کاربران سیستم
- **مهندس فرآیند**: پایش بلادرنگ، تحلیل سناریو، تنظیم مدل.
- **اپراتور اتاق کنترل**: هشدارها، پیش‌بینی کیفیت، توصیه‌های عملیاتی.
- **مدیر تولید**: داشبورد KPI، گزارش‌های کیفیت، تحلیل روند.
- **واحد IT/OT**: مدیریت دسترسی، یکپارچه‌سازی داده، نگهداری زیرساخت.

### 2.3 محیط عملیاتی
- سرورهای داخلی پتروشیمی جم (On-Premise) یا ابر خصوصی.
- سیستم‌عامل لینوکس (ترجیحاً RHEL 8+).
- Docker/Kubernetes برای استقرار میکروسرویس‌ها.
- ارتباط امن با شبکه صنعتی (Purdue Model سطح 3.5).

### 2.4 محدودیت‌های طراحی
- تأخیر پیش‌بینی کیفیت نباید بیش از 30 ثانیه باشد.
- مدل‌های مکانیستیک باید قابلیت اجرا در CPUهای معمولی را داشته باشند.
- تمام داده‌ها باید در داخل مرز سازمان باقی بمانند.
- رعایت الزامات امنیتی و ممیزی.

### 2.5 وابستگی‌ها
- دسترسی به دیتای DCS از طریق OPC UA/DA.
- اتصال به Historian (مانند PI System یا Aspen InfoPlus.21).
- اتصال به LIMS برای داده‌های آزمایشگاهی.
- API سیستم APC موجود.

---

## 3. الزامات عملکردی

### FR-1: دریافت و یکپارچه‌سازی داده‌ها
| شناسه | نیازمندی | اولویت |
|-------|-----------|--------|
| FR-1.1 | سیستم باید از پروتکل OPC UA با امنیت Sign & Encrypt پشتیبانی کند. | ضروری |
| FR-1.2 | پشتیبانی از MQTT/Sparkplug B برای داده‌های IoT. | مطلوب |
| FR-1.3 | اتصال به Historian با REST API یا SDK برای خواندن داده‌های تاریخی. | ضروری |
| FR-1.4 | جمع‌آوری داده‌های آزمایشگاهی (LIMS) به صورت فایل CSV/Excel یا API. | ضروری |
| FR-1.5 | اعتبارسنجی داده‌ها: محدوده فیزیکی، نرخ تغییر، شناسایی Outlier. | ضروری |

**نمونه کد سنتتیک (اتصال OPC UA):**
```python
from opcua import Client
import ssl

client = Client("opc.tcp://10.12.5.20:4840")
client.set_security_string("Basic256Sha256,SignAndEncrypt,cert.pem,key.pem")
client.connect()
node = client.get_node("ns=2;i=103")  # Temperature Reactor R-201
temp = node.get_value()
print(f"Reactor Temp: {temp}°C")
```

### FR-2: حسگرهای مجازی (Soft Sensors)
| شناسه | نیازمندی | اولویت |
|-------|-----------|--------|
| FR-2.1 | توسعه مدل‌های حسگر مجازی برای متغیرهای کیفی: MI، دانسیته، نسبت مذاب، کسر کوپلیمر. | ضروری |
| FR-2.2 | استفاده از روش‌های PLS، PCA، Gaussian Process و شبکه‌های عصبی. | ضروری |
| FR-2.3 | به‌روزرسانی مدل‌ها به صورت دوره‌ای یا بر اساس خطای پیش‌بینی. | ضروری |
| FR-2.4 | ارزیابی عملکرد با R²، RMSE و MAPE روی داده‌های تست. | ضروری |

**نمونه کد سنتتیک (مدل PLS):**
```python
from sklearn.cross_decomposition import PLSRegression
import numpy as np

# X_train: دمای راکتور، فشار، نسبت هیدروژن/اتیلن، خوراک کومونومر
# y_train: شاخص مذاب (MI)
model = PLSRegression(n_components=4, scale=True)
model.fit(X_train, y_train)

def predict_mi(X_new):
    return model.predict(X_new)[0][0]
```

### FR-3: مدل مکانیستیک پلیمریزاسیون
| شناسه | نیازمندی | اولویت |
|-------|-----------|--------|
| FR-3.1 | مدل سینتیکی جامع برای پلیمریزاسیون اتیلن و پروپیلن (کاتالیزور زیگلر-ناتا یا متالوسن). | ضروری |
| FR-3.2 | شبیه‌سازی توزیع وزن مولکولی (MWD) و توزیع ترکیب کوپلیمر (CCD). | ضروری |
| FR-3.3 | مدل انتقال حرارت راکتور (جکت، کندانسور) و هیدرودینامیک فازها. | ضروری |
| FR-3.4 | حل معادلات ODE با روش‌های عددی پایدار (LSODA, BDF). | ضروری |
| FR-3.5 | قابلیت صادرات و واردات مدل به فرمت FMU/FMI برای هم‌شبیه‌سازی. | مطلوب |

**نمونه کد سنتتیک (سینتیک ساده پلیمریزاسیون):**
```python
import numpy as np
from scipy.integrate import solve_ivp

def kinetics(t, y, params):
    # y = [M, C, T] : monomer conc, catalyst conc, temp
    M, C, T = y
    kp = params['A0'] * np.exp(-params['Ea']/(8.314*T))
    kd = params['A0d'] * np.exp(-params['Ead']/(8.314*T))
    dMdt = -kp * C * M
    dCdt = -kd * C
    dTdt = params['UA']*(params['Tj'] - T)/(params['rho']*params['Cp']*params['V'])
    return [dMdt, dCdt, dTdt]

sol = solve_ivp(kinetics, [0, 3600], [5.0, 0.01, 343], args=(params,), method='LSODA')
```

### FR-4: مدل هیبریدی (مکانیستیک + ML)
| شناسه | نیازمندی | اولویت |
|-------|-----------|--------|
| FR-4.1 | ترکیب مدل سینتیکی با مدل خطای یادگیری ماشین (Residual Learning). | ضروری |
| FR-4.2 | استفاده از شبکه‌های عصبی برای تصحیح پارامترهای سینتیکی به صورت آنلاین. | مطلوب |
| FR-4.3 | ذخیره‌سازی نسخه‌های مختلف مدل و مدیریت چرخه حیات مدل (MLOps). | ضروری |

**نمونه کد سنتتیک (تصحیح خطا):**
```python
import torch
import torch.nn as nn

class ResidualCorrector(nn.Module):
    def __init__(self, input_dim, hidden=64):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(input_dim, hidden),
            nn.ReLU(),
            nn.Linear(hidden, 1)
        )
    def forward(self, x):
        return self.net(x)

# y_hybrid = y_mechanistic + residual_model(X)
```

### FR-5: شبیه‌سازی و پیش‌بینی بلادرنگ
| شناسه | نیازمندی | اولویت |
|-------|-----------|--------|
| FR-5.1 | اجرای مدل در بازه‌های زمانی قابل تنظیم (مثلاً هر 1 دقیقه). | ضروری |
| FR-5.2 | پیش‌بینی کیفیت محصول 30 دقیقه تا 2 ساعت آینده. | ضروری |
| FR-5.3 | تشخیص انحراف فرآیند و هشدار زودهنگام. | ضروری |
| FR-5.4 | شبیه‌سازی What-if با تغییر پارامترهای ورودی. | ضروری |

### FR-6: بهینه‌سازی کیفیت محصول
| شناسه | نیازمندی | اولویت |
|-------|-----------|--------|
| FR-6.1 | بهینه‌سازی نقاط تنظیم (H2/C2، دمای راکتور، خوراک کومونومر) برای دستیابی به MI هدف. | ضروری |
| FR-6.2 | الگوریتم‌های بهینه‌سازی غیرخطی (SQP، GA، PSO) با قیود عملیاتی. | ضروری |
| FR-6.3 | ارائه توصیه‌ها به اپراتور یا ارسال مستقیم به APC. | مطلوب |
| FR-6.4 | محاسبه سود اقتصادی هر سناریو. | مطلوب |

**نمونه کد سنتتیک (بهینه‌سازی MI):**
```python
from scipy.optimize import minimize

def objective(u):
    # u = [H2/C2, Temp, Comonomer/C2]
    MI_pred = hybrid_model(u)
    return (MI_pred - MI_target)**2 + 0.1*np.sum((u-u0)**2)

bounds = [(0.1, 1.5), (75, 90), (0.01, 0.15)]
res = minimize(objective, u0, method='SLSQP', bounds=bounds)
optimal_setpoints = res.x
```

### FR-7: سناریوسازی و تحلیل What-if
| شناسه | نیازمندی | اولویت |
|-------|-----------|--------|
| FR-7.1 | امکان تغییر متغیرهای ورودی به صورت دستی یا اسلایدر. | ضروری |
| FR-7.2 | اجرای موازی چندین سناریو و مقایسه نتایج. | ضروری |
| FR-7.3 | ذخیره‌سازی سناریوها برای استفاده مجدد. | ضروری |

### FR-8: تشخیص ناهنجاری و هشدار
| شناسه | نیازمندی | اولویت |
|-------|-----------|--------|
| FR-8.1 | تشخیص ناهنجاری با Isolation Forest، LSTM-AE یا PCA. | ضروری |
| FR-8.2 | ارسال هشدار از طریق ایمیل، پیامک یا اعلان داشبورد. | ضروری |
| FR-8.3 | تعیین سطح هشدار (Info, Warning, Critical). | ضروری |

### FR-9: داشبورد و گزارش‌گیری
| شناسه | نیازمندی | اولویت |
|-------|-----------|--------|
| FR-9.1 | نمایش روندهای بلادرنگ متغیرهای اصلی و کیفیت پیش‌بینی‌شده. | ضروری |
| FR-9.2 | نمودارهای توزیع وزن مولکولی و ترکیب کوپلیمر. | ضروری |
| FR-9.3 | گزارش‌های روزانه، هفتگی و ماهانه کیفیت. | ضروری |
| FR-9.4 | خروجی PDF/Excel. | ضروری |

### FR-10: مدیریت کاربران و امنیت
| شناسه | نیازمندی | اولویت |
|-------|-----------|--------|
| FR-10.1 | احراز هویت با Active Directory یا LDAP. | ضروری |
| FR-10.2 | کنترل دسترسی مبتنی بر نقش (RBAC). | ضروری |
| FR-10.3 | ثبت تمام رویدادها (Audit Log) با مهر زمانی. | ضروری |
| FR-10.4 | رمزنگاری ارتباطات TLS 1.3. | ضروری |

---

## 4. الزامات غیرعملکردی

| شناسه | دسته | نیازمندی |
|-------|------|----------|
| NFR-1 | کارایی | تأخیر پیش‌بینی کیفیت ≤ 30 ثانیه |
| NFR-2 | کارایی | توان پردازش 5000 تگ با نرخ 1 ثانیه |
| NFR-3 | دسترس‌پذیری | 99.9% در طول دوره عملیات |
| NFR-4 | مقیاس‌پذیری | افزایش ظرفیت با افزودن Node بدون توقف |
| NFR-5 | امنیت | انطباق با IEC 62443-3-3 سطح SL2 |
| NFR-6 | نگهداری | مستندسازی کامل API و مدل‌ها |
| NFR-7 | قابلیت اطمینان | MTBF ≥ 8760 ساعت |
| NFR-8 | بازیابی | RPO ≤ 5 دقیقه، RTO ≤ 15 دقیقه |

---

## 5. الزامات داده‌ای

### 5.1 منابع داده
| منبع | پروتکل | نرخ | توضیحات |
|------|--------|-----|---------|
| DCS | OPC UA | 1s | دما، فشار، جریان، سطح |
| Historian | REST/SDK | 1min | داده‌های تاریخی |
| LIMS | CSV/API | 2-4h | نتایج آزمایشگاهی MI، دانسیته |
| APC | OPC UA/API | 30s | نقاط تنظیم و وضعیت |

### 5.2 مدل داده
```sql
CREATE TABLE process_data (
    ts TIMESTAMPTZ NOT NULL,
    tag VARCHAR(64) NOT NULL,
    value DOUBLE PRECISION,
    quality INT,
    PRIMARY KEY (tag, ts)
);

CREATE TABLE quality_predictions (
    ts TIMESTAMPTZ PRIMARY KEY,
    product_grade VARCHAR(20),
    predicted_mi DOUBLE PRECISION,
    predicted_density DOUBLE PRECISION,
    model_version VARCHAR(20)
);
```

---

## 6. الزامات رابط کاربری و API

### 6.1 رابط کاربری
- داشبورد واکنش‌گرا (React/Angular) با نمودارهای Plotly/D3.
- نمایش P&ID ساده‌شده با مقادیر زنده.
- اسلایدرهای سناریوسازی.

### 6.2 API
- RESTful API با مستندات OpenAPI 3.0.
- WebSocket برای داده‌های بلادرنگ.
- نمونه:
```
GET /api/v1/predict/{unit}/quality?horizon=60
POST /api/v1/whatif
{
  "unit": "PP-1",
  "changes": {"H2/C2": 0.35, "Temp": 78},
  "horizon_min": 120
}
```

---

## 7. معماری پیشنهادی

```mermaid
graph TD
    A[DCS/OPC UA] --> B[Data Ingestion Service]
    C[Historian] --> B
    D[LIMS] --> B
    B --> E[Message Bus Kafka/MQTT]
    E --> F[Digital Twin Engine]
    F --> G[Mechanistic Model]
    F --> H[ML Models]
    F --> I[Hybrid Corrector]
    I --> J[Optimization Service]
    J --> K[Recommendation / APC]
    F --> L[Anomaly Detection]
    F --> M[Dashboard Backend]
    M --> N[Web UI]
```

- **استقرار**: Kubernetes برای مقیاس‌پذیری، هر سرویس در کانتینر جدا.
- **ذخیره‌سازی**: TimescaleDB یا InfluxDB برای سری زمانی، PostgreSQL برای داده‌های مرجع.
- **مدیریت مدل**: MLflow یا DVC برای نسخه‌بندی.

---

## 8. بنچمارک بین‌المللی و درس‌آموخته‌ها

بر اساس تحلیل پلتفرم‌های جهانی، ویژگی‌های زیر به این SRS اضافه شدند:

| پلتفرم مرجع | ویژگی کلیدی | افزوده به SRS |
|-------------|-------------|---------------|
| **AVEVA Digital Twin** | مدل‌های FMI/FMU و یکپارچه‌سازی با شبیه‌ساز | FR-3.5 صادرات FMU |
| **AspenTech Hybrid Models** | ترکیب مدل‌های سینتیکی با ML | FR-4 مدل هیبریدی |
| **Siemens COMOS** | مدیریت چرخه حیات دارایی | FR-10 مدیریت دارایی (اختیاری) |
| **Honeywell Forge** | هشدار پیش‌بینانه و RTO بلادرنگ | FR-6 بهینه‌سازی |
| **Cognite Data Fusion** | مدل داده صنعتی و دسترسی به داده‌های تاریخی | NFR-6 و مدل داده |
| **SEEQ** | تحلیل داده و کار با Historian | FR-1.3 اتصال Historian |

---

## 9. نمونه کدهای سنتتیک

### 9.1 سرویس کالیبراسیون مدل با فیلتر کالمن گروهی (EnKF)
```python
import numpy as np

def enkf_update(ensemble, observation, R):
    """
    ensemble: shape (N_state, N_ens)
    observation: scalar
    R: observation noise variance
    """
    N_state, N_ens = ensemble.shape
    H = np.zeros((1, N_state))
    H[0, 0] = 1  # observe first state
    # forecast mean and covariance
    xf_mean = np.mean(ensemble, axis=1)
    Pf = np.cov(ensemble)
    # Kalman gain
    K = Pf @ H.T @ np.linalg.inv(H @ Pf @ H.T + R)
    # analysis update
    innovation = observation - H @ xf_mean
    ensemble_analysis = np.zeros_like(ensemble)
    for i in range(N_ens):
        ensemble_analysis[:, i] = ensemble[:, i] + K @ (innovation + np.random.normal(0, np.sqrt(R)))
    return ensemble_analysis
```

### 9.2 پردازش جریان داده با Kafka
```python
from kafka import KafkaProducer, KafkaConsumer
import json

producer = KafkaProducer(
    bootstrap_servers='kafka:9092',
    value_serializer=lambda v: json.dumps(v).encode('utf-8')
)

def send_measurement(tag, value, ts):
    msg = {'tag': tag, 'value': value, 'ts': ts}
    producer.send('process_data', value=msg)

consumer = KafkaConsumer(
    'quality_predictions',
    bootstrap_servers='kafka:9092',
    value_deserializer=lambda m: json.loads(m.decode('utf-8'))
)
for message in consumer:
    handle_prediction(message.value)
```

### 9.3 تشخیص ناهنجاری با Isolation Forest
```python
from sklearn.ensemble import IsolationForest

model = IsolationForest(n_estimators=100, contamination=0.01, random_state=42)
model.fit(X_train_normal)

def is_anomaly(x_new):
    score = model.decision_function([x_new])[0]
    return score < -0.05  # threshold
```

### 9.4 API پیش‌بینی کیفیت (FastAPI)
```python
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

app = FastAPI()

class QualityRequest(BaseModel):
    unit: str
    inputs: dict

@app.post("/api/v1/predict/quality")
async def predict_quality(req: QualityRequest):
    try:
        prediction = digital_twin.predict(req.inputs)
        return {"unit": req.unit, "prediction": prediction}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
```

### 9.5 شبیه‌سازی و سناریوسازی موازی
```python
from concurrent.futures import ThreadPoolExecutor

def run_scenario(scenario_id, changes):
    model = DigitalTwinModel(version='v2.3.1')
    model.apply_changes(changes)
    result = model.simulate(horizon=120)
    return scenario_id, result

scenarios = [
    {'id': 's1', 'changes': {'H2/C2': 0.30, 'Temp': 78}},
    {'id': 's2', 'changes': {'H2/C2': 0.35, 'Temp': 80}},
    {'id': 's3', 'changes': {'H2/C2': 0.40, 'Temp': 82}},
]

with ThreadPoolExecutor(max_workers=3) as executor:
    futures = [executor.submit(run_scenario, s['id'], s['changes']) for s in scenarios]
    for f in futures:
        print(f.result())
```

---

## 10. پذیرش و تست

### 10.1 معیارهای پذیرش
- خطای پیش‌بینی MI روی داده‌های تست کمتر از 5% MAPE.
- تأخیر سیستم از دریافت داده تا نمایش پیش‌بینی کمتر از 30 ثانیه در 95% موارد.
- تحمل خطا: از کار افتادن یک سرویس، خللی در کل سیستم ایجاد نکند.
- تست نفوذ مطابق چک‌لیست IEC 62443.

### 10.2 سناریوهای تست
| شناسه | تست | انتظار |
|-------|-----|--------|
| T-1 | تغییر ناگهانی دمای راکتور | هشدار در کمتر از 10 ثانیه |
| T-2 | داده از دست رفته از DCS | استفاده از آخرین مقدار معتبر و اعلام هشدار |
| T-3 | سناریوی What-if با تغییر کومونومر | نمایش پیش‌بینی کیفیت جدید |
| T-4 | بهینه‌سازی برای MI هدف | ارائه نقاط تنظیم در محدوده مجاز |

---

## 11. ریسک‌ها

| ریسک | احتمال | تأثیر | راهکار |
|------|--------|-------|--------|
| عدم تطابق مدل سینتیکی با واقعیت | متوسط | زیاد | کالیبراسیون دوره‌ای با داده LIMS و استفاده از مدل هیبریدی |
| تأخیر شبکه OPC UA | کم | متوسط | استفاده از بافر محلی و بروکر Kafka |
| مقاومت اپراتور در پذیرش سیستم | متوسط | متوسط | آموزش و نمایش ارزش افزوده |
| تغییر گرید محصول | زیاد | کم | طراحی مدل برای چند گرید |

---

**پایان سند**.
