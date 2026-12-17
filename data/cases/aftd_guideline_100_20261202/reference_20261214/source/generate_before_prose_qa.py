"""Offline synthetic-case authoring. Never import this file in an inference worker."""
from __future__ import annotations
import hashlib
import itertools
import json
import random
import re
import secrets
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path
import pymupdf

ROOT = Path(__file__).resolve().parents[5]
OLD = ROOT / 'data/cases/aftd_guideline_100_20261202'
DATA = ROOT / 'data/cases/aftd_guideline_100_20261214'
NOTES = OLD / 'inputs/notes_20261214'
REF = OLD / 'reference_20261214'
DOMAINS = ['hypertension', 'vision', 'hearing', 'blackout', 'diabetes']
LABELS = {'fit':'适任','unfit':'不适任','insufficient_information':'信息不足'}
SECTIONS = {'vision':(1,'1. Vision'),'hearing':(2,'2. Hearing'),
 'hypertension':(2,'3. Cardiovascular system - blood pressure'),
 'diabetes':(2,'4. Diabetes'),'blackout':(3,'5. Musculoskeletal / neurological system - blackout history')}
FORBIDDEN = re.compile(r'\b(?:fit|unfit|fitness|eligible|ineligible|suitable|unsuitable|pass|fail|passed|failed)\b|\binsufficient[ _-]+information\b|\b(?:meets?|satisf(?:y|ies))\s+(?:the\s+)?(?:medical\s+)?(?:standard|criteria)|\b(?:safe|unsafe)\s+to\s+drive\b|\b(?:must|should|may)\s+not\s+drive\b|适任|不适任|信息不足|reference_label|expected_label|answer_key|rule_id|source_id',re.I)
RNG = random.Random(202612140917)

def dump(path,obj):
 path.parent.mkdir(parents=True,exist_ok=True)
 path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def aggregate(labels):return 'unfit' if 'unfit' in labels else 'insufficient_information' if 'insufficient_information' in labels else 'fit'
def q(text,value,unit,metric):return dict(text=text,value=value,unit=unit,metric_code=metric)
def module(qual,quant,pages,reason):
 assert len(qual)==len(quant)==4
 return dict(qual=qual,quant=quant,pages=pages,reason=reason)

CONTEXTS = ['refrigerated-goods depot','regional school-bus interchange','municipal maintenance yard',
 'intercity freight terminal','rural livestock transport base','airport transfer depot','building-supplies warehouse',
 'community transport hub','regional fuel-distribution depot','port logistics centre','parcel sorting centre',
 'quarry dispatch office','coach touring base','agricultural supply centre','waste collection depot','rail-replacement bus depot']

# Every module episode is newly authored. No previous case or prediction is used.
def hypertension(label,j):
 setting=CONTEXTS[j%16]
 if label=='fit':
  mode=j%4
  s=142+2*(j%9);d=82+2*(j%6)
  if mode==3:s,d=170,100
  readings=[s,d,s-2,d-2,s-4,d]
  qual=[f'The driver attends after a roster change at the {setting}; hypertension is managed with an unchanged prescription.',
   'Medication review records alertness throughout the shift and no light-headedness on standing or slowing of reactions.',
   'The treating specialist has reviewed the serial readings and the physical demands of loading and driving.',
   'Examination and the treating history document no cardiac, neurological or visual symptoms attributable to target-organ injury.']
  quant=[q(f'The seated clinic series on separate appointments is {s}/{d}, {s-2}/{d-2} and {s-4}/{d} mmHg; repeated cuff measurements agreed at each appointment.',readings,'mmHg','serial_resting_bp'),
   q(f'Today the resting readings are {s-3}/{d-1} and {s-5}/{d-2} mmHg.',[s-3,d-1,s-5,d-2],'mmHg','repeat_bp'),
   q(f'The unchanged treatment and objective control have been observed for {6+j%7} weeks in the specialist follow-up record.',6+j%7,'weeks','documented_control_interval'),
   q(f'The most recent specialist review was {8+2*j} days ago and planned ongoing review is at 12 months.',[8+2*j,12],'days;months','review_interval')]
  reason='分次静息血压记录没有持续超过商业驾驶的严格大于界值；如已进入治疗随访路径，控制已持续超过四周，且无药物影响或相关靶器官损害。'
 else:
  if label=='unfit':
   if j%3==0:s,d=176+2*j,92+j%4
   elif j%3==1:s,d=154+j,103+j%5
   else:s,d=174+j,104+j%4
   qual=[f'At the {setting}, the driver reports recurring pressure-like morning headache despite taking the prescribed tablets.',
    'The clinic has checked cuff size, seated rest and adherence, with similar measurements on distinct visits.',
    'The treating clinician has documented that the present regimen has not produced sustained control; a medication adjustment is being arranged.',
    'The driver remains alert and denies chest pain; the symptom interview does not remove the repeated blood-pressure findings.']
   quant=[q(f'The clinic record contains separate-visit readings of {s}/{d}, {s+2}/{d+1} and {s+4}/{d+2} mmHg, corroborated by repeats.',[s,d,s+2,d+1,s+4,d+2],'mmHg','serial_resting_bp'),
    q(f'After rest today the blood pressure is {s+1}/{d+1}, repeated as {s+3}/{d+2} mmHg.',[s+1,d+1,s+3,d+2],'mmHg','repeat_bp'),
    q(f'The objective record spans {19+3*j} days on the present regimen.',19+3*j,'days','uncontrolled_interval'),
    q(f'On {3+j%3} separately dated clinic visits, repeated measurements corroborated the elevated component.',3+j%3,'visits','independent_observations')]
   reason='已确认的多次独立就诊血压持续大于170 mmHg收缩压或100 mmHg舒张压，当前没有有效控制的替代路径；不是依据单次高值判定。'
  else:
   s,d=178+3*j,96+2*j
   qual=[f'The driver has recently moved from the {setting} and reports an earlier hypertension diagnosis, but the old clinic has not supplied its serial record.',
    'The available entry is an isolated workplace measurement; it does not state whether the cuff or a seated repeat was used.',
    'The driver describes occasional head pressure but no current chest pain or faintness.',
    'The treating clinician is arranging repeated resting measurements and has not yet established whether the elevated component persists.']
   quant=[q(f'The only available workplace blood-pressure entry is {s}/{d} mmHg.',[s,d],'mmHg','isolated_bp'),
    q(f'The accompanying electronic display showed a pulse of {74+3*j} beats/min; there is no second blood-pressure value.',74+3*j,'beats/min','pulse'),
    q(f'The record contains 1 dated blood-pressure observation from {2+j} days ago.',[1,2+j],'observations;days','record_coverage'),
    q(f'The current prescription began {5+2*j} days ago; no longitudinal treatment-response measurements are attached.',5+2*j,'days','treatment_record_interval')]
   reason='只有一个未复测的高血压记录，尚不能建立“持续超标”，也没有建立治疗后控制状态；需保留记录不足而不是把一次读数直接当成持续超标。'
 return module(qual,quant,[99],reason)

def vision(label,j):
 setting=CONTEXTS[(j+5)%16]
 if label=='fit':
  r,l=[(6,12),(9,18),(6,18),(9,12)][j%4];field=150+2*(j%6)
  qual=[f'The driver at the {setting} reports distance blur only when the usual spectacles are removed.',
   'With the prescribed lenses, the driver describes single images of traffic signs and no double images on looking ahead or to either side.',
   'Optometric review documents stable refraction, no visual-field defect and no progressive ocular disease.',
   'The driver wears the same spectacles during work; eye movements and the peripheral-awareness examination are recorded as normal.']
  quant=[q(f'With the usual spectacles, Snellen acuity is right 6/{r}, left 6/{l}, binocular 6/{r}.',[6,r,6,l,6,r],'Snellen','corrected_acuity'),
   q(f'Reliable binocular perimetry spans {field} degrees horizontally within 10 degrees above and below the midline, with no scotoma.',[field,10],'degrees','binocular_field'),
   q(f'Without spectacles, Snellen acuity is right 6/{18+6*(j%3)} and left 6/{24+6*(j%2)}.',[6,18+6*(j%3),6,24+6*(j%2)],'Snellen','uncorrected_acuity'),
   q(f'The optometric review was {11+3*j} days ago; repeat testing confirmed the same corrected acuities on 2 trials.',[11+3*j,2],'days;trials','acuity_reliability')]
  pages=[220,221];reason='矫正后较好眼不差于6/9、较差眼不差于6/18，视野无缺损且无相关复视；矫正镜片的使用已经记录，不把裸眼较差单独判成不适任。'
 elif label=='unfit':
  if j%3==0:
   angle=6+j
   qual=[f'The driver at the {setting} sees overlapping images of the same road sign despite using the current spectacles.',
    'The orthoptic examination reproduces binocular double images near straight-ahead gaze; the finding is not physiological diplopia.',
    'The symptom is present with the best available correction and has not resolved during ordinary head movement.',
    'The ophthalmologist has completed the assessment and documented the persistent double-image symptom.']
   quant=[q(f'Binocular diplopia is reproduced at {angle} degrees from central fixation.',angle,'degrees','central_diplopia_extent'),
    q('Best-corrected Snellen acuity is right 6/6 and left 6/9.',[6,6,6,9],'Snellen','corrected_acuity'),
    q(f'The finding is present on {2+j%3} repeated orthoptic examinations.',2+j%3,'examinations','diplopia_reliability'),
    q('The measured binocular horizontal field is 156 degrees, with no additional field defect.',156,'degrees','binocular_field')]
   pages=[222];reason='确认存在距中央固视20度以内的非生理性复视，商业驾驶该情形不支持无条件或条件适任；正常视力和视野不能抵销该限制。'
  elif j%3==1:
   best,worse=12+3*(j%2),24+6*(j%3)
   qual=[f'The driver at the {setting} cannot reliably resolve distance lettering even with the newly checked prescription.',
    'Refraction has been repeated and the treating optometrist records that these are the best obtainable corrected acuities.',
    'There is no double vision, and the driver is not waiting for an unperformed refraction to explain the result.',
    'The ocular assessment documents stable residual distance-vision impairment rather than a transient problem with dirty lenses.']
   quant=[q(f'Best-corrected Snellen acuity is right 6/{best} and left 6/{worse}.',[6,best,6,worse],'Snellen','best_corrected_acuity'),
    q('Reliable binocular horizontal perimetry spans 154 degrees without a scotoma.',154,'degrees','binocular_field'),
    q(f'On a repeated chart at {6} metres, right acuity remains 6/{best} and left remains 6/{worse}.',[6,6,best,6,worse],'metres;Snellen','repeat_best_acuity'),
    q(f'The repeated refraction and chart measurements were completed {3+j} days ago.',3+j,'days','optometric_record_age')]
   pages=[220];reason='已测得的最佳矫正较好眼仍差于6/9；即使考虑较差眼的条件路径，也不满足较好眼视力前提。'
  else:
   field=112+2*j
   qual=[f'The driver at the {setting} repeatedly overlooks objects approaching from the same side.',
    'Ophthalmic review documents a stable homonymous field defect, with reliable testing and no expectation of rapid recovery.',
    'The driver sees single images with the usual lenses; the principal documented deficit concerns peripheral vision.',
    'The specialist has reviewed the actual perimetry rather than relying on a confrontation screen.']
   quant=[q(f'Reliable binocular horizontal field extent is {field} degrees within 10 degrees above and below the midline.',[field,10],'degrees','defective_binocular_field'),
    q('Corrected Snellen acuity is right 6/6 and left 6/12.',[6,6,6,12],'Snellen','corrected_acuity'),
    q(f'Repeat perimetry records a horizontal extent of {field-2} degrees.',field-2,'degrees','repeat_defective_field'),
    q(f'The stable field defect has been documented for {9+j} months.',9+j,'months','field_defect_duration')]
   pages=[221];reason='已确认视野缺损且可靠测得的水平范围小于140度，不能由良好中央视力替代商业驾驶条件路径的视野前提。'
 else:
  qual=[f'The driver at the {setting} reports recent distance blur and has been prescribed new lenses that were not brought to this appointment.',
   'The chart in the referral gives unaided readings only; no best-corrected acuity is recorded.',
   'The driver denies double images, and bedside peripheral screening is recorded as normal.',
   'The optometrist has arranged corrected testing; neither eye has a current documented corrected chart result.']
  a,b=18+6*j,24+6*j
  quant=[q(f'The only Snellen entries are unaided right 6/{a} and left 6/{b}.',[6,a,6,b],'Snellen','uncorrected_acuity_only'),
   q(f'The prescription was issued {4+j} days ago without an attached corrected-acuity result.',4+j,'days','prescription_age'),
   q('The chart was viewed at 6 metres; the corrected rows on the form are blank.',6,'metres','chart_distance'),
   q(f'The next corrected examination is booked in {2+j} days.',2+j,'days','corrected_test_pending')]
  pages=[220];reason='裸眼视力不能替代缺失的最佳矫正视力；现有资料没有确认不可矫正的限制，也不能确认矫正后已达到商业驾驶要求。'
 return module(qual,quant,pages,reason)

def hearing(label,j):
 setting=CONTEXTS[(j+9)%16];freq='0.5, 1, 2 and 3 kHz'
 if label=='fit':
  mode=j%3
  if mode==0:
   a=18+2*(j%7);rv=[a,a+4,a+6,a+8];lv=[48+j,51+j,54+j,57+j]
   qual=[f'The driver at the {setting} describes difficulty localising quiet speech on the poorer-hearing side.',
    'Conversation and work instructions are understood without amplification using the better ear.',
    'Audiology documents stable asymmetric hearing loss with no fluctuating symptoms.',
    'There is no hearing-aid dependence or distracting amplification during the reported work tasks.']
   quant=[q(f'Unaided right-ear thresholds at {freq} are {", ".join(map(str,rv))} dB.',[.5,1,2,3,*rv],'kHz;dB','right_unaided_audiogram'),
    q(f'Unaided left-ear thresholds at {freq} are {", ".join(map(str,lv))} dB.',[.5,1,2,3,*lv],'kHz;dB','left_unaided_audiogram'),
    q(f'Repeat right-ear four-frequency mean is {sum(rv)/4:g} dB.',sum(rv)/4,'dB','better_ear_repeat_mean'),
    q(f'The audiology review took place {6+2*j} days ago.',6+2*j,'days','audiology_review_age')]
  elif mode==1:
   rv=[53+j,57+j,59+j,61+j];lv=[58+j,61+j,63+j,65+j];aided=[23+j%5,27+j%5,29+j%5,31+j%5]
   qual=[f'The driver at the {setting} relies on the regularly used hearing aid for spoken loading instructions.',
    'The audiologist has checked the device, its settings and the current working conditions, with no distracting amplification reported.',
    'With the prescribed device the driver consistently hears instructions and warning sounds; the condition is stable.',
    'The treating audiologist has documented the device-use arrangements and periodic hearing review.']
   quant=[q(f'Unaided thresholds at {freq} are right {", ".join(map(str,rv))} and left {", ".join(map(str,lv))} dB.',[.5,1,2,3,*rv,*lv],'kHz;dB','bilateral_unaided_audiogram'),
    q(f'Aided right-ear thresholds at {freq} are {", ".join(map(str,aided))} dB.',[.5,1,2,3,*aided],'kHz;dB','aided_better_ear_audiogram'),
    q(f'Repeated aided four-frequency mean is {sum(aided)/4:g} dB.',sum(aided)/4,'dB','repeat_aided_mean'),
    q(f'The device review was {7+j} days ago and repeat hearing review is arranged after 12 months.',[7+j,12],'days;months','hearing_review_interval')]
  else:
   a=48+j;rv=[a,a+3,a+6,a+7];lv=[a+8,a+10,a+12,a+14]
   qual=[f'The driver at the {setting} has longstanding hearing loss and distracting amplification, so individualised assessment used a visually adapted cab.',
    'The ENT clinician and practical assessor have reviewed hearing history, the actual vehicle, route demands and the completed practical observations.',
    'Using the documented mirrors and warning display, the driver consistently noticed and responded to the relevant hazards without prompting.',
    'The assessment specifies the assistive-equipment arrangements and the ongoing audiology-review plan.']
   quant=[q(f'Unaided thresholds at {freq} are right {", ".join(map(str,rv))} and left {", ".join(map(str,lv))} dB.',[.5,1,2,3,*rv,*lv],'kHz;dB','bilateral_unaided_audiogram'),
    q(f'The better-ear aided four-frequency mean is {44+j%5} dB.',44+j%5,'dB','aided_mean'),
    q(f'In the individualised practical record, the driver independently responded to all {8+j%4} of {8+j%4} vehicle-specific warning tasks.',[8+j%4,8+j%4],'tasks','practical_observation'),
    q(f'The ENT and practical review was {9+j} days ago and planned follow-up is at 12 months.',[9+j,12],'days;months','individual_review_interval')]
  pages=[117,119,120];reason='按较好耳四频均值、有效助听或已经完成并记录良好实际任务表现的个体化路径判断；不把较差耳或助听后仍高于界值自动当成永久排除。'
 elif label=='unfit':
  a=62+2*j;rv=[a,a+3,a+5,a+8];lv=[a+6,a+9,a+12,a+14]
  qual=[f'The driver at the {setting} cannot reliably detect the relevant warnings in the actual vehicle even after amplification was adjusted.',
   'The ENT clinician and practical assessor completed an individualised assessment using the proposed mirrors and warning display.',
   'During the observed task the driver repeatedly missed hazards and needed the assessor to intervene; the proposed adaptations did not overcome the deficit.',
   'The assessment records these persisting task limitations rather than merely stating that an appointment was attended.']
  quant=[q(f'Unaided thresholds at {freq} are right {", ".join(map(str,rv))} and left {", ".join(map(str,lv))} dB.',[.5,1,2,3,*rv,*lv],'kHz;dB','bilateral_unaided_audiogram'),
   q(f'The better-ear aided four-frequency mean remains {47+j} dB.',47+j,'dB','aided_mean'),
   q(f'In the completed practical observations the driver missed {3+j%3} of {8+j%3} warning tasks despite the specified adaptations.',[3+j%3,8+j%3],'tasks','practical_hazard_observation'),
   q(f'The assessor intervened on {2+j%2} occasions in that practical observation.',2+j%2,'interventions','assessor_interventions')]
  pages=[117,119,120];reason='不是仅凭听力阈值判定：助听不能补偿，并已完成个体化评估，实际危险识别仍不良且需要干预，当前没有建立可行补偿路径。'
 else:
  if j%2==0:
   qual=[f'The driver at the {setting} reports hearing difficulty, particularly for high-pitched instructions.',
    'The audiogram upload omits the high-frequency entry needed for the specified four-frequency average in both ears.',
    'The clinician has requested complete audiometry; no aided or individualised task assessment is available.',
    'The available speech observations do not resolve the missing audiometric information.']
   a=27+2*j
   quant=[q(f'Unaided right-ear thresholds at 0.5, 1 and 2 kHz are {a}, {a+4} and {a+7} dB; the 3 kHz entry is absent.',[.5,1,2,a,a+4,a+7,3],'kHz;dB','incomplete_right_audiogram'),
    q(f'Unaided left-ear thresholds at 0.5, 1 and 2 kHz are {a+3}, {a+5} and {a+8} dB; the 3 kHz entry is absent.',[.5,1,2,a+3,a+5,a+8,3],'kHz;dB','incomplete_left_audiogram'),
    q(f'The incomplete audiogram was recorded {3+j} days ago.',3+j,'days','audiogram_age'),
    q('Only 3 of the 4 required frequencies have a value for either ear.',[3,4],'frequencies','audiogram_coverage')]
  else:
   a=57+j
   qual=[f'The driver at the {setting} describes hearing-aid amplification that does not resolve warning-sound difficulty.',
    'The audiologist has requested an individualised assessment of the actual driving tasks and possible assistive equipment.',
    'That assessment has been booked, but no practical observations or specialist individualised conclusion are attached.',
    'The present record therefore describes an untested adaptation pathway rather than an observed inability to use it.']
   quant=[q(f'Unaided thresholds at {freq} are right {a}, {a+3}, {a+6}, {a+9} and left {a+5}, {a+8}, {a+10}, {a+13} dB.',[.5,1,2,3,a,a+3,a+6,a+9,a+5,a+8,a+10,a+13],'kHz;dB','bilateral_unaided_audiogram'),
    q(f'The better-ear aided four-frequency mean is {43+j} dB.',43+j,'dB','aided_mean'),
    q(f'The individualised assessment is booked in {5+j} days.',5+j,'days','individual_assessment_pending'),
    q('There are 0 completed practical-observation records in the referral bundle.',0,'records','practical_record_coverage')]
  pages=[117,119,120];reason='缺失关键频率或缺少必要个体化评估结果，尚不能确认可行路径或确定其失败；助听后高值本身不等于商业驾驶必然不适任。'
 return module(qual,quant,pages,reason)


def blackout(label,j):
 setting=CONTEXTS[(j+2)%16]
 triggers=['venous cannulation','a blood-donation needle procedure','a dental local-anaesthetic injection','a vaccination needle procedure',
 'suturing a hand laceration','a skin-biopsy injection','removal of a surgical drain','a supervised blood sample',
 'a painful wound dressing in a treatment room','a minor-procedure local injection','removal of stitches in a clinic','an intravenous line insertion']
 if label=='fit' and j<12:
  trigger=triggers[j];days=35+11*j
  qual=[f'The driver from the {setting} briefly lost awareness during {trigger}, while seated or lying down in the treatment area.',
   'Witnesses describe pallor, sweating and nausea followed by prompt orientation after the procedure was stopped and the driver was reclined.',
   'The clinician has established procedure-triggered vasovagal syncope; there is no spontaneous, exertional or seated-driving episode in the history.',
   'Clinical review records full recovery and identifies the specific medical-procedure trigger as absent from the driving duties.']
  quant=[q(f'The single event occurred {days} days before this assessment.',days,'days','vasovagal_elapsed_time'),
   q(f'Witnessed impaired awareness lasted approximately {8+2*j} seconds, with prompt recovery.',8+2*j,'seconds','event_duration'),
   q('The detailed history records 1 procedure-related episode and 0 episodes without that trigger.',[1,0],'episodes','triggered_event_count'),
   q(f'Follow-up documents 0 recurrent episodes over the intervening {days} days.',[0,days],'episodes;days','recurrence_record')]
  pages=[68,69];reason='诱因明确且不可能在驾驶任务中重复的医疗操作性血管迷走性晕厥，已经恢复；不应套用不明原因晕厥的五年或十年间隔。'
 elif label=='fit':
  months=66+5*(j-12)
  qual=[f'The driver from the {setting} reports a remote isolated blackout whose mechanism remained undetermined after specialist investigation.',
   'The specialist has reviewed the complete event chronology, absence of recurrence and current health in relation to the actual driving duties.',
   'No seizure disorder, recurrent syncope or other ongoing cause has been identified; annual specialist review is documented.',
   'The specialist record includes a stable examination and an uninterrupted event-free interval since that isolated event.']
  quant=[q(f'The record documents 1 isolated undetermined blackout, {months} months before this assessment.',[1,months],'episodes;months','single_undetermined_interval'),
   q(f'The reviewed follow-up contains 0 further blackouts throughout those {months} months.',[0,months],'episodes;months','recurrence_interval'),
   q(f'The current specialist examination was {10+j} days ago.',10+j,'days','specialist_review_age'),
   q('The recorded specialist follow-up interval is 12 months.',12,'months','specialist_review_interval')]
  pages=[70];reason='单次原因不明晕厥后已超过五年且无复发，适当专科已完成当前评估并安排至少年度复查，支持条件适任路径。'
 elif label=='unfit':
  multi=j%2==1;months=22+3*j if not multi else 74+3*j
  qual=[f'The driver from the {setting} has completed cardiovascular and neurological investigation, but no mechanism explaining the blackout history was established.',
   'The specialist record confirms that the events were not procedure-triggered vasovagal episodes and no treated alternative cause has been identified.',
   'The driver currently feels well and has not had a more recent event; those observations are recorded alongside the confirmed event dates.',
   'No exceptional-case assessment from the specialist or licensing authority is recorded.']
  count=2 if multi else 1
  quant=[q(f'The specialist chronology records {count} undetermined blackout episodes; the latest was {months} months ago.',[count,months],'episodes;months','undetermined_event_interval'),
   q('The two episodes were separated by 72 hours.' if multi else f'The sole recorded episode involved approximately {25+j} seconds of impaired awareness.',72 if multi else 25+j,'hours' if multi else 'seconds','event_separation_or_duration'),
   q(f'No further blackout is recorded during the following {months} months.',months,'months','event_free_observation'),
   q(f'The completed specialist investigation report is dated {14+j} days before this assessment.',14+j,'days','investigation_record_age')]
  pages=[70,71];reason='已确定为原因不明的晕厥：单次距今不足五年，或相隔至少一天的多次距最近不足十年；没有例外批准材料，当前感觉良好不能抵销等待期。'
 else:
  multi=j%2==1;lo,hi=(117,123) if multi else (57,63);count=2 if multi else 1
  qual=[f'The driver from the {setting} has completed a specialist work-up without a determined mechanism for the historical blackout events.',
   'The specialist records no known recurrence but reports inconsistent dates in the archived emergency and employer files.',
   'The clinician has requested the original dated hospital record; the event date has not yet been reconciled.',
   'There is no documented alternative diagnosis or exceptional-case decision that resolves the uncertain chronology.']
  quant=[q(f'The latest undetermined event is variously dated between {lo} and {hi} months before this assessment.',[lo,hi],'months','unresolved_time_interval'),
   q(f'The records agree on {count} event' + ('s separated by 48 hours.' if multi else ' in the historical episode.'),[count,48] if multi else count,'episodes;hours' if multi else 'episodes','event_count'),
   q(f'The specialist reviewed the conflicting documents {5+j} days ago.',5+j,'days','chronology_review_age'),
   q('There are 2 conflicting date sources and 0 reconciled original event-date records.',[2,0],'records','chronology_coverage')]
  pages=[70,71];reason='事件性质已调查，但时间区间跨过单次五年或多次十年的界值，原始日期尚未核实；不能任取区间一端给出确定结论。'
 return module(qual,quant,pages,reason)


def diabetes(label,j):
 setting=CONTEXTS[(j+7)%16];hb=round(6.4+.1*(j%9),1)
 if label=='fit':
  kind=j%3;days=98+3*j
  common=['Review records no diabetes-related visual, cardiovascular or foot-control impairment.',
   'The driver describes reliable early warning of falling glucose and has not needed another person to administer glucose.']
  if kind==0:
   qual=[f'The driver at the {setting} manages established type two diabetes using meals and regular activity alone, without glucose-lowering medication.',
    'The treating doctor records stable daily function and no symptomatic low-glucose episode.',*common]
   reason='单纯饮食运动管理且没有影响驾驶的并发症或相关症状，不额外要求仅适用于药物或胰岛素治疗的专科条件许可材料。'
  elif kind==1:
   qual=[f'The driver at the {setting} uses metformin alone for type two diabetes and keeps regular meals through the roster.',
    'The initial endocrinology assessment is documented; the specialist, general practitioner and licensing authority have agreed ongoing annual GP review.',*common]
   reason='二型糖尿病仅用二甲双胍，初始专科评估、联合同意的年度复查、低血糖感知及无相关并发症均有记录，支持条件适任。'
  else:
   qual=[f'The driver at the {setting} uses insulin with a consistent meal and monitoring routine.',
    'The diabetes specialist has reviewed the full monitoring record, treatment behaviour, preserved warning symptoms and the actual commercial driving duties.',*common]
   reason='胰岛素治疗者已经提供至少三个月血糖记录及专科复核，感知保留、治疗方案明确、无近期严重低血糖或相关终末器官影响，支持条件适任。'
  quant=[q(f'The reviewed glucose log covers {days} days; pre-duty readings range from {6.1+.1*(j%3):.1f} to {9.2+.1*(j%4):.1f} mmol/L.',[days,round(6.1+.1*(j%3),1),round(9.2+.1*(j%4),1)],'days;mmol/L','documented_glucose_log'),
   q(f'HbA1c is {hb:.1f}% at the current review; the clinician does not use that value alone to describe episodic glucose risk.',hb,'%','hba1c'),
   q(f'The reviewed history records 0 externally treated hypoglycaemic events during the past {18+j} months.',[0,18+j],'events;months','severe_event_history'),
   q(f'The treating review was {7+j} days ago with a recorded 12-month review interval.',[7+j,12],'days;months','diabetes_review_interval')]
  pages=[110,112,113]
 elif label=='unfit':
  recent=8+2*j
  qual=[f'The insulin-treated driver at the {setting} became confused during an ordinary meal routine and could not take carbohydrate independently.',
   'A colleague had to administer glucose while the driver remained responsive; the event was not self-treated.',
   'The subsequent clinic record documents continued difficulty recognising falling glucose and the treatment plan is still being reassessed.',
   'No completed post-event specialist reassessment resolving the recent episode is available.']
  quant=[q(f'The externally treated episode occurred {recent} days before this assessment.',recent,'days','recent_assisted_event_interval'),
   q(f'Capillary glucose measured during that episode was {2.0+.1*(j%4):.1f} mmol/L.',round(2.0+.1*(j%4),1),'mmol/L','assisted_event_glucose'),
   q(f'The diabetes review records HbA1c {hb:.1f}%, alongside the unresolved recent episode.',hb,'%','hba1c'),
   q(f'The available post-event monitoring log covers only {recent-1} days.',recent-1,'days','post_event_record_interval')]
  pages=[103,104,105,113];reason='近期发生需要他人实际施治的严重低血糖，距今明显短于通常六周的恢复观察期，且感知及专科复评尚未解决；清醒并不排除严重事件。'
 else:
  qual=[f'The insulin-treated driver at the {setting} brings a short recent glucose record after the previous device was replaced.',
   'The driver reports preserved warning symptoms and no recent episode requiring someone else to administer treatment.',
   'The referral does not include the preceding monitoring data or the diabetes specialist assessment of commercial driving.',
   'Current examination records no apparent diabetes-related functional impairment, but the longer monitoring history has not been recovered.']
  days=14+5*j
  quant=[q(f'The supplied glucose log covers {days} days, with values from {5.9+.1*j:.1f} to {9.4+.1*j:.1f} mmol/L.',[days,round(5.9+.1*j,1),round(9.4+.1*j,1)],'days;mmol/L','partial_glucose_log'),
   q(f'Current HbA1c is {hb:.1f}%.',hb,'%','hba1c'),
   q(f'Insulin treatment has continued for {4+j} years, but older device exports are absent.',4+j,'years','insulin_duration'),
   q(f'A specialist appointment is booked in {8+j} days.',8+j,'days','specialist_review_pending')]
  pages=[110,113];reason='当前血糖和自述未确证限制，但胰岛素商业驾驶所需的至少三个月记录及专科意见缺失，不能用HbA1c或短期日志替代。'
 return module(qual,quant,pages,reason)

BUILDERS={m:globals()[m] for m in DOMAINS}

def main():
 if (DATA/'manifest.json').exists():
  import sys
  assert '--revise-before-inference' in sys.argv, 'Dataset already frozen; refusing overwrite'
  assert not (ROOT/'outputs/experiments/fresh100_q35_q4_screened_d2_20261214/manifest.json').exists(), 'Inference protocol is frozen'
 plan=[]
 for m in DOMAINS:
  for label in ['fit']*6+['unfit']*2+['insufficient_information']*2:
   plan.append(dict(case_id='CASE-'+secrets.token_hex(4).upper(),modules=[m],module_labels={m:label}))
 for ia,ib in itertools.combinations(range(5),2):
  a,b=DOMAINS[ia],DOMAINS[ib]
  # Regular tournament orientation balances which domain has the unknown finding.
  unknown=a if (ib-ia)%5 in (1,2) else b
  for labels in [('fit','fit'),('unfit','fit'),('fit','unfit'),('unfit','unfit'),
    ('insufficient_information','fit') if unknown==a else ('fit','insufficient_information')]:
   plan.append(dict(case_id='CASE-'+secrets.token_hex(4).upper(),modules=[a,b],module_labels=dict(zip([a,b],labels))))
 if (REF/'authoring_plan.json').exists():plan=json.loads((REF/'authoring_plan.json').read_text())
 else:RNG.shuffle(plan)
 for c in plan:c['expected_label']=aggregate(c['module_labels'].values())
 dump(REF/'authoring_plan.json',plan)
 counts=defaultdict(Counter);module_counts=Counter();pairs=Counter();serial=defaultdict(int)
 inventory=[];answers=[];public=[];clinical_seen=set()
 oldnotes=[p.read_text() for p in (OLD/'inputs/notes').glob('*.txt')]
 old_ids={p.stem for p in (OLD/'inputs/notes').glob('*.txt')}
 def norm(t):return re.sub(r'CASE-[A-F0-9]{8}|Assessment date:[^\n]*','',t)
 old_shingles=[set(zip(*(norm(t).lower().split()[k:] for k in range(3)))) for t in oldnotes]
 nearest=[]
 for c in plan:
  cid=c['case_id'];mods=c['modules'];assert cid not in old_ids
  qual=[];quant=[];reasons=[];pages=set()
  for m in mods:
   label=c['module_labels'][m];j=serial[m,label];serial[m,label]+=1
   e=BUILDERS[m](label,j);pages.update(e['pages']);reasons.append(m+'：'+e['reason'])
   qs,ns=e['qual'],e['quant']
   if len(mods)==2:
    qs=[qs[0]+' '+qs[1],qs[2]+' '+qs[3]]
    ns=[q(ns[k]['text']+' '+ns[k+2]['text'],[ns[k]['value'],ns[k+2]['value']],ns[k]['unit']+';'+ns[k+2]['unit'],ns[k]['metric_code']+'+'+ns[k+2]['metric_code']) for k in range(2)]
   qual.extend(dict(module=m,text=t) for t in qs);quant.extend(dict(module=m,**v) for v in ns)
  assert len(qual)==len(quant)==4
  lines=['CLINICAL ASSESSMENT RECORD','Record ID: '+cid,'Assessment date: 14 December 2026','Assessment standard: Commercial vehicle driver','']
  for m in sorted(mods,key=lambda k:SECTIONS[k]):
   lines.extend([SECTIONS[m][1],'Symptoms and functional observations:'])
   lines.extend('- '+v['text'] for v in qual if v['module']==m)
   lines.append('Measurements and clinical records:');lines.extend('- '+v['text'] for v in quant if v['module']==m);lines.append('')
  note='\n'.join(lines)
  assert not FORBIDDEN.search(note),(cid,FORBIDDEN.search(note).group())
  for v in qual:assert not re.search(r'\d',v['text'])
  for v in quant:assert re.search(r'\d',v['text'])
  assert norm(note) not in clinical_seen;clinical_seen.add(norm(note))
  assert all(norm(note)!=norm(old) for old in oldnotes)
  sh=set(zip(*(norm(note).lower().split()[k:] for k in range(3))))
  nearest.append(max(len(sh&old)/max(1,len(sh|old)) for old in old_shingles))
  path=NOTES/(cid+'.txt');path.write_text(note,encoding='utf-8')
  inventory.append(dict(case_id=cid,input=str(path.relative_to(ROOT)),sha256=sha(path),modules=mods,cohort='aftd_guideline_100_20261214'))
  answers.append(dict(case_id=cid,reference_label=c['expected_label'],reference_label_zh=LABELS[c['expected_label']],disease_count=len(mods),modules=mods,
   module_labels=c['module_labels'],rationale_zh='；'.join(reasons),pdf_pages=sorted(pages),printed_pages=[p-11 for p in sorted(pages)],input_sha256=sha(path)))
  public.append(dict(case_id=cid,modules=mods,qualitative_findings=qual,quantitative_findings=quant,text=note))
  counts['single' if len(mods)==1 else 'double'][c['expected_label']]+=1;module_counts.update(mods)
  if len(mods)==2:pairs[tuple(mods)]+=1
 assert counts['single']==Counter(fit=30,unfit=10,insufficient_information=10)
 assert counts['double']==Counter(fit=10,unfit=30,insufficient_information=10)
 assert module_counts==Counter({m:30 for m in DOMAINS})
 assert len(pairs)==10 and set(pairs.values())=={5}
 assert all(serial[m,'fit']==16 and serial[m,'unfit']==10 and serial[m,'insufficient_information']==4 for m in DOMAINS)
 assert len({a['sha256'] for a in inventory})==100
 dump(DATA/'input_inventory.json',inventory)
 (DATA/'cases.jsonl').write_text(''.join(json.dumps(p,ensure_ascii=False)+'\n' for p in public))
 stats=dict(cases=100,single=dict(counts['single']),double=dict(counts['double']),domain_appearances=dict(module_counts),pairs={'+'.join(k):v for k,v in pairs.items()},qualitative_items=4,quantitative_items=4)
 dump(REF/'answer_key.json',dict(schema_version='1.0',label_origin='Predetermined before authoring; based on AP-G56-22; independent of tested model predictions',clinical_validation='AI-authored engineering references; not clinician-adjudicated',statistics=stats,cases=answers))
 (REF/'answer_key.md').write_text('# 新100例独立参考答案\n\n仅用于全部100例推理结束后的独立评分；禁止输入模型或RAG索引。\n\n|病例编号|参考标签|病种数|\n|---|---|---:|\n'+'\n'.join(f"|{a['case_id']}|{a['reference_label_zh']}|{a['disease_count']}|" for a in answers)+'\n',encoding='utf-8')
 pdf=ROOT/'data/knowledge/raw/ap_g56_22.pdf';doc=pymupdf.open(pdf);relevant=sorted({p for a in answers for p in a['pdf_pages']})
 dump(REF/'guideline_pages.json',dict(source=str(pdf.relative_to(ROOT)),sha256=sha(pdf),pages=[dict(pdf_page=p,printed_page=p-11,text=doc[p-1].get_text()) for p in relevant]))
 dump(REF/'validation_report.json',dict(status='passed',statistics=stats,previous_case_ids_overlap=0,previous_normalized_bodies_overlap=0,
  max_nearest_previous_trigram_jaccard=max(nearest),mean_nearest_previous_trigram_jaccard=sum(nearest)/100,
  body_label_scan='passed',opaque_ids='passed',source_guideline_sha256=sha(pdf),model_evaluation_status='not_run'))
 manifest=dict(dataset_id='aftd_guideline_100_20261214',created_date='2026-12-14',synthetic=True,cases=100,
  input_directory=str(NOTES.relative_to(ROOT)),reference_directory=str(REF.relative_to(ROOT)),
  input_inventory_sha256=sha(DATA/'input_inventory.json'),source_form_sha256=sha(ROOT/'AFTD2022_Clinical_Record.pdf'),source_guideline_sha256=sha(pdf),
  source_form='AFTD2022_Clinical_Record.pdf',source_guideline=str(pdf.relative_to(ROOT)),authoring_source_sha256=sha(Path(__file__)),
  balance='4 qualitative and4 quantitative information entries per case; paired cases2+2 per domain',
  prior_dataset='aftd_guideline_100_20261202',text_overlap_with_prior=0,
  sibling_directories={'notes_same_parent':NOTES.parent==(OLD/'inputs/notes').parent,'references_same_parent':REF.parent==(OLD/'reference').parent})
 dump(DATA/'manifest.json',manifest)
 (DATA/'README.md').write_text('# 全新100例病例 · 2026-12-14\n\n该批病例按2022临床表单和AP-G56-22重新编写，不复用旧病例正文、编号或预测。\n\n正文：`'+str(NOTES.relative_to(ROOT))+'`，与旧`notes`并列。\n\n参考答案：`'+str(REF.relative_to(ROOT))+'`，与旧`reference`并列。\n\n每例4项症状/功能描述、4项数字观察。单病种50例（五类各10）；双病种50例（十种组合各5）。单病种30适任/10不适任/10信息不足；双病种10适任/30不适任/10信息不足。仅TXT正文及本例检索证据进入模型。\n\n参考标签是AI编写的工程参考答案。新一轮模型推理结束之前不使用它评分或调整程序。\n',encoding='utf-8')
 print(json.dumps(dict(statistics=stats,max_old_similarity=max(nearest),locations=manifest['sibling_directories']),ensure_ascii=False,indent=2))

if __name__=='__main__':main()
