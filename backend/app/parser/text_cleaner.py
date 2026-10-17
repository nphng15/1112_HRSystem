import re
import unicodedata
from typing import List, Optional
from bs4 import BeautifulSoup
import nltk
from nltk.corpus import stopwords
from nltk.stem import WordNetLemmatizer
from nltk.tokenize import word_tokenize
from nltk.corpus import wordnet

for res in ['stopwords', 'wordnet', 'punkt']:
    try:
        nltk.data.find(f'corpora/{res}' if res != 'punkt' else f'tokenizers/{res}')
    except LookupError:
        nltk.download(res, quiet=True)


class TextCleaner:
    def __init__(
        self,
        remove_html: bool = True,
        lowercase: bool = True,
        remove_stopwords: bool = True,
        lemmatize: bool = True,
        custom_stopwords: Optional[List[str]] = None
    ):
        self.remove_html = remove_html
        self.lowercase = lowercase
        self.remove_stopwords = remove_stopwords
        self.lemmatize = lemmatize
        
        try:
            self.stop_words = set(stopwords.words('english'))
        except Exception:
            self.stop_words = set()
            
        ats_noise = {
            'curriculum', 'vitae', 'resume', 'page', 'description', 'summary',
            'responsibilities', 'duties', 'included', 'including', 'work', 'experience'
        }
        self.stop_words.update(ats_noise)
        
        if custom_stopwords:
            self.stop_words.update(custom_stopwords)
            
        self.lemmatizer = WordNetLemmatizer()

    def _get_wordnet_pos(self, treebank_tag: str) -> str:
        """Chuyển đổi POS tag từ NLTK sang format WordNet cho Lemmatizer tốt hơn."""
        if treebank_tag.startswith('J'):
            return wordnet.ADJ
        elif treebank_tag.startswith('V'):
            return wordnet.VERB
        elif treebank_tag.startswith('N'):
            return wordnet.NOUN
        elif treebank_tag.startswith('R'):
            return wordnet.ADV
        else:
            return wordnet.NOUN

    def strip_html(self, text: str) -> str:
        """Loại bỏ thẻ HTML và chuyển các ký tự mã hóa HTML (&amp;, &lt;...) về ký tự chuẩn."""
        if not text:
            return ""
        soup = BeautifulSoup(text, "html.parser")
        return soup.get_text(separator=" ")

    def clean_text(self, text: str) -> str:
        """
        Quy trình tiền xử lý toàn diện cho Resume & Job Description.
        """
        if not text or not isinstance(text, str):
            return ""

        if self.remove_html:
            text = self.strip_html(text)

        text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('utf-8')

        if self.lowercase:
            text = text.lower()

        text = re.sub(r'http\S+|www\.\S+', ' ', text)
        text = re.sub(r'[^\w\s\-\.]', ' ', text)
        
        try:
            tokens = word_tokenize(text)
        except Exception:
            tokens = text.split()

        cleaned_tokens = []
        
        if self.lemmatize and tokens:
            try:
                pos_tags = nltk.pos_tag(tokens)
            except Exception:
                pos_tags = [(t, 'N') for t in tokens]
                
            for word, tag in pos_tags:
                word_clean = word.strip(".-_")
                if not word_clean or len(word_clean) <= 1:
                    continue
                if self.remove_stopwords and word_clean.lower() in self.stop_words:
                    continue
                wn_pos = self._get_wordnet_pos(tag)
                lemma = self.lemmatizer.lemmatize(word_clean, pos=wn_pos)
                cleaned_tokens.append(lemma)
        else:
            for word in tokens:
                word_clean = word.strip(".-_")
                if not word_clean or len(word_clean) <= 1:
                    continue
                if self.remove_stopwords and word_clean.lower() in self.stop_words:
                    continue
                cleaned_tokens.append(word_clean)

        cleaned_str = " ".join(cleaned_tokens)
        cleaned_str = re.sub(r'\s+', ' ', cleaned_str).strip()
        
        return cleaned_str


def preprocess_text(text: str) -> str:
    cleaner = TextCleaner()
    return cleaner.clean_text(text)


if __name__ == "__main__":
    sample_html_cv = """
    <html>
        <body>
            <h1>CURRICULUM VITAE - JOHN DOE</h1>
            <p>Email: john.doe@example.com | Phone: (123) 456-7890</p>
            <p>Experienced Data Scientist with 5+ years developing Machine Learning models and handling Big Data pipelines.</p>
            <ul>
                <li>Developed predictive algorithms using Python, PyTorch, and SQL.</li>
                <li>Optimized Hadoop clusters reducing execution time by 35%.</li>
            </ul>
        </body>
    </html>
    """
    cleaner = TextCleaner()
    result = cleaner.clean_text(sample_html_cv)
    print("--- RAW HTML CV ---")
    print(sample_html_cv.strip())
    print("\n--- CLEANED & LEMMATIZED TEXT ---")
    print(result)
