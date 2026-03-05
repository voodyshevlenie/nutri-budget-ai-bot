"""
Модуль распознавания продуктов с помощью YOLO (Ultralytics)
"""
import logging
from pathlib import Path
from ultralytics import YOLO
import torch

logger = logging.getLogger(__name__)

class YoloFoodDetector:
    """Детектор продуктов на основе YOLOv8"""
    
    # ============================================
    # 🍎 РАСШИРЕННЫЙ СПИСОК ПРОДУКТОВ
    # ============================================
    FOOD_CLASSES = {
        # ===== ФРУКТЫ =====
        'apple': 'яблоко',
        'banana': 'банан',
        'orange': 'апельсин',
        'grape': 'виноград',
        'watermelon': 'арбуз',
        'strawberry': 'клубника',
        'peach': 'персик',
        'pear': 'груша',
        'cherry': 'вишня',
        'plum': 'слива',
        'pineapple': 'ананас',
        'mango': 'манго',
        'lemon': 'лимон',
        'lime': 'лайм',
        'coconut': 'кокос',
        'pomegranate': 'гранат',
        'apricot': 'абрикос',
        'grapefruit': 'грейпфрут',
        'kiwi': 'киви',
        'melon': 'дыня',
        
        # ===== ОВОЩИ =====
        'broccoli': 'брокколи',
        'carrot': 'морковь',
        'cucumber': 'огурец',
        'tomato': 'помидор',
        'potato': 'картофель',
        'onion': 'лук',
        'garlic': 'чеснок',
        'cabbage': 'капуста',
        'cauliflower': 'цветная капуста',
        'bell pepper': 'болгарский перец',
        'chili pepper': 'острый перец',
        'spinach': 'шпинат',
        'lettuce': 'салат',
        'celery': 'сельдерей',
        'zucchini': 'кабачок',
        'eggplant': 'баклажан',
        'pumpkin': 'тыква',
        'radish': 'редис',
        'beetroot': 'свекла',
        'corn': 'кукуруза',
        'pea': 'горох',
        'bean': 'фасоль',
        'asparagus': 'спаржа',
        'mushroom': 'гриб',
        
        # ===== МЯСО И РЫБА =====
        'meat': 'мясо',
        'chicken': 'курица',
        'pork': 'свинина',
        'beef': 'говядина',
        'fish': 'рыба',
        'salmon': 'лосось',
        'shrimp': 'креветки',
        'egg': 'яйцо',
        'sausage': 'колбаса',
        'bacon': 'бекон',
        'ham': 'ветчина',
        'turkey': 'индейка',
        
        # ===== МОЛОЧНЫЕ ПРОДУКТЫ =====
        'milk': 'молоко',
        'cheese': 'сыр',
        'yogurt': 'йогурт',
        'butter': 'масло',
        'cream': 'сливки',
        'sour cream': 'сметана',
        'cottage cheese': 'творог',
        
        # ===== ГОТОВАЯ ЕДА =====
        'pizza': 'пицца',
        'sandwich': 'сэндвич',
        'burger': 'бургер',
        'hot dog': 'хот-дог',
        'french fries': 'картошка фри',
        'pasta': 'паста',
        'spaghetti': 'спагетти',
        'rice': 'рис',
        'soup': 'суп',
        'salad': 'салат',
        'bread': 'хлеб',
        'toast': 'тост',
        'pancake': 'блин',
        'waffle': 'вафля',
        'donut': 'пончик',
        'cake': 'торт',
        'pie': 'пирог',
        'cookie': 'печенье',
        'ice cream': 'мороженое',
        'chocolate': 'шоколад',
        'candy': 'конфета',
        
        # ===== НАПИТКИ =====
        'water': 'вода',
        'juice': 'сок',
        'soda': 'газировка',
        'coffee': 'кофе',
        'tea': 'чай',
        'beer': 'пиво',
        'wine': 'вино',
        'bottle': 'бутылка',
        
        # ===== ПОСУДА И УПАКОВКА (для контекста) =====
        'cup': 'чашка',
        'glass': 'стакан',
        'wine glass': 'бокал',
        'bowl': 'миска',
        'plate': 'тарелка',
        'fork': 'вилка',
        'knife': 'нож',
        'spoon': 'ложка',
        'bottle': 'бутылка',
        'jar': 'банка',
        'can': 'банка',
        'box': 'коробка',
        'bag': 'пакет',
    }
    
    # ============================================
    # 📊 ПРАВИЛА ПОДСЧЁТА ДЛЯ РАЗНЫХ ПРОДУКТОВ
    # ============================================
    COUNTING_RULES = {
        # Фрукты и овощи (штуки)
        'яблоко': {'unit': 'шт', 'per_detection': 1},
        'банан': {'unit': 'шт', 'per_detection': 1},
        'апельсин': {'unit': 'шт', 'per_detection': 1},
        'лимон': {'unit': 'шт', 'per_detection': 1},
        'груша': {'unit': 'шт', 'per_detection': 1},
        'персик': {'unit': 'шт', 'per_detection': 1},
        'помидор': {'unit': 'шт', 'per_detection': 1},
        'огурец': {'unit': 'шт', 'per_detection': 1},
        'картофель': {'unit': 'шт', 'per_detection': 1},
        'морковь': {'unit': 'шт', 'per_detection': 1},
        'лук': {'unit': 'шт', 'per_detection': 1},
        'чеснок': {'unit': 'шт', 'per_detection': 1},
        'перец': {'unit': 'шт', 'per_detection': 1},
        'баклажан': {'unit': 'шт', 'per_detection': 1},
        'кабачок': {'unit': 'шт', 'per_detection': 1},
        
        # Продукты, которые обычно в упаковках
        'яйцо': {'unit': 'шт', 'per_detection': 1},  # Но для лотка будет особая логика
        'молоко': {'unit': 'л', 'per_detection': 1},
        'кефир': {'unit': 'л', 'per_detection': 1},
        'сок': {'unit': 'л', 'per_detection': 1},
        'вода': {'unit': 'л', 'per_detection': 1},
        
        # Сыпучие продукты
        'мука': {'unit': 'кг', 'per_detection': 1},
        'сахар': {'unit': 'кг', 'per_detection': 1},
        'крупа': {'unit': 'кг', 'per_detection': 1},
        'рис': {'unit': 'кг', 'per_detection': 1},
        'макароны': {'unit': 'кг', 'per_detection': 1},
        
        # Продукты, которые обычно весовые
        'мясо': {'unit': 'кг', 'per_detection': 0.5},
        'рыба': {'unit': 'кг', 'per_detection': 0.5},
        'сыр': {'unit': 'кг', 'per_detection': 0.2},
        'колбаса': {'unit': 'кг', 'per_detection': 0.3},
        
        # Готовая еда (порционно)
        'пицца': {'unit': 'шт', 'per_detection': 0.25},
        'бургер': {'unit': 'шт', 'per_detection': 1},
        'хот-дог': {'unit': 'шт', 'per_detection': 1},
        'сэндвич': {'unit': 'шт', 'per_detection': 1},
        'салат': {'unit': 'порц', 'per_detection': 1},
        'суп': {'unit': 'порц', 'per_detection': 1},
    }
    
    # COCO dataset class names (полный список)
    COCO_NAMES = [
        'person', 'bicycle', 'car', 'motorcycle', 'airplane', 'bus', 'train', 'truck', 'boat',
        'traffic light', 'fire hydrant', 'stop sign', 'parking meter', 'bench', 'bird', 'cat',
        'dog', 'horse', 'sheep', 'cow', 'elephant', 'bear', 'zebra', 'giraffe', 'backpack',
        'umbrella', 'handbag', 'tie', 'suitcase', 'frisbee', 'skis', 'snowboard', 'sports ball',
        'kite', 'baseball bat', 'baseball glove', 'skateboard', 'surfboard', 'tennis racket',
        'bottle', 'wine glass', 'cup', 'fork', 'knife', 'spoon', 'bowl', 'banana', 'apple',
        'sandwich', 'orange', 'broccoli', 'carrot', 'hot dog', 'pizza', 'donut', 'cake', 'chair',
        'couch', 'potted plant', 'bed', 'dining table', 'toilet', 'tv', 'laptop', 'mouse',
        'remote', 'keyboard', 'cell phone', 'microwave', 'oven', 'toaster', 'sink', 'refrigerator',
        'book', 'clock', 'vase', 'scissors', 'teddy bear', 'hair drier', 'toothbrush'
    ]
    
    def __init__(self, model_name='yolov8n.pt', confidence=0.5):
        self.model_name = model_name
        self.confidence = confidence
        self.model = None
        self._load_model()
    
    def _load_model(self):
        try:
            self.model = YOLO(self.model_name)
            logger.info(f"✅ Модель YOLO загружена: {self.model_name}")
        except Exception as e:
            logger.error(f"❌ Ошибка загрузки модели: {e}")
            raise
    
    def detect_products(self, image_path: str) -> list[dict]:
        logger.info(f"📸 Начинаем анализ фото: {image_path}")
        
        if not Path(image_path).exists():
            logger.error(f"❌ Файл не найден: {image_path}")
            return []
        
        try:
            results = self.model(image_path, conf=self.confidence)
            
            if isinstance(results, torch.Tensor):
                return self._process_tensor_results(results)
            elif isinstance(results, list):
                return self._process_list_results(results)
            else:
                if hasattr(results, '__iter__'):
                    return self._process_list_results(list(results))
                return []
            
        except Exception as e:
            logger.error(f"❌ Ошибка при детекции: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def _process_list_results(self, results: list) -> list[dict]:
        logger.info(f"🔄 Обрабатываем список результатов")
        detections = {}
        
        for i, result in enumerate(results):
            if isinstance(result, torch.Tensor):
                tensor_results = self._process_tensor_results(result)
                for prod in tensor_results:
                    name = prod['name']
                    if name in detections:
                        detections[name] += prod['quantity']
                    else:
                        detections[name] = prod['quantity']
                continue
            
            if hasattr(result, 'boxes') and result.boxes is not None:
                boxes = result.boxes
                
                if hasattr(boxes, 'data'):
                    box_data = boxes.data.cpu().numpy()
                    
                    for box in box_data:
                        if len(box) >= 6:
                            conf, cls_id = box[4], int(box[5])
                            
                            if hasattr(result, 'names'):
                                class_name = result.names.get(cls_id, f"unknown_{cls_id}")
                            elif 0 <= cls_id < len(self.COCO_NAMES):
                                class_name = self.COCO_NAMES[cls_id]
                            else:
                                class_name = f"class_{cls_id}"
                            
                            if class_name in self.FOOD_CLASSES:
                                product_name = self.FOOD_CLASSES[class_name]
                                
                                if product_name in detections:
                                    detections[product_name] += 1
                                else:
                                    detections[product_name] = 1
        
        return self._convert_detections_to_products(detections)
    
    def _process_tensor_results(self, results: torch.Tensor) -> list[dict]:
        logger.info(f"🔄 Обрабатываем тензор результатов")
        detections = {}
        
        if results.dim() == 3:
            for batch_idx in range(results.shape[0]):
                for box_idx in range(results.shape[1]):
                    box = results[batch_idx, box_idx]
                    if torch.sum(box) == 0:
                        continue
                    
                    if len(box) >= 6:
                        conf = float(box[4])
                        class_id = int(box[5])
                        
                        if 0 <= class_id < len(self.COCO_NAMES):
                            class_name = self.COCO_NAMES[class_id]
                            
                            if class_name in self.FOOD_CLASSES:
                                product_name = self.FOOD_CLASSES[class_name]
                                
                                if product_name in detections:
                                    detections[product_name] += 1
                                else:
                                    detections[product_name] = 1
        
        elif results.dim() == 2:
            for box_idx in range(results.shape[0]):
                box = results[box_idx]
                if len(box) >= 6:
                    conf = float(box[4])
                    class_id = int(box[5])
                    
                    if 0 <= class_id < len(self.COCO_NAMES):
                        class_name = self.COCO_NAMES[class_id]
                        
                        if class_name in self.FOOD_CLASSES:
                            product_name = self.FOOD_CLASSES[class_name]
                            
                            if product_name in detections:
                                detections[product_name] += 1
                            else:
                                detections[product_name] = 1
        
        return self._convert_detections_to_products(detections)
    
    def _convert_detections_to_products(self, detections: dict) -> list[dict]:
        """Преобразует обнаружения в продукты с учётом правил подсчёта"""
        products = []
        
        for product_name, count in detections.items():
            # Применяем правила подсчёта
            if product_name in self.COUNTING_RULES:
                rule = self.COUNTING_RULES[product_name]
                quantity = count * rule['per_detection']
                unit = rule['unit']
            else:
                quantity = float(count)
                unit = 'шт'
            
            # Особая логика для яиц (лоток)
            if product_name == 'яйцо' and count >= 6:
                logger.info(f"   🥚 Найдено {count} яиц, добавляем как лоток (10 шт)")
                quantity = 10.0
                unit = 'шт'
            
            products.append({
                'name': product_name,
                'quantity': round(quantity, 1),
                'unit': unit,
            })
        
        return products
    
    def get_available_products(self) -> list:
        """Возвращает список продуктов, которые умеет распознавать модель"""
        return sorted(list(set(self.FOOD_CLASSES.values())))


async def analyze_food_photo(image_path: str) -> list[dict] | None:
    try:
        logger.info("🚀 Создаем детектор YOLO")
        detector = YoloFoodDetector()
        products = detector.detect_products(image_path)
        
        if products:
            logger.info(f"✅ YOLO успешно распознал: {products}")
            return products
        else:
            logger.warning("⚠️ YOLO не нашел продуктов")
            return None
            
    except Exception as e:
        logger.error(f"❌ Ошибка в analyze_food_photo: {e}")
        return None