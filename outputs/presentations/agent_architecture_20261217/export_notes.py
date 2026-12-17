from pathlib import Path
from pptx import Presentation
from PIL import Image
from markitdown import MarkItDown
base=Path(__file__).parent
file=base/'职业适任Agent_两张论文结构图.pptx'
p=Presentation(file)
md='# 两张论文结构图：设计与流程说明\n\n日期：2026-12-17。PPT中的节点、连线、覆盖矩阵均为原生可编辑元素。每页对应一张图；PNG为6000×3375像素，PDF用于矢量排版。\n\n'
md+='第一张依据本地实际执行代码绘制，第二张为未来设计建议。未改动或启动任何模型实验。现有“5种病”实际包括疾病、症状与功能域，因此图中统一写为“病种／功能域”。\n\n'
for i,s in enumerate(p.slides,1):
    md+=f'## 图 {i}\n\n'+s.notes_slide.notes_text_frame.text+'\n\n'
(base/'结构图设计与编排说明.md').write_text(md)
(base/'content_check.md').write_text(MarkItDown().convert(str(file)).text_content)
for i,name in [(1,'图1_当前100例优化方法'),(2,'图2_统一Agent扩展规划')]:
    src=base/f'figure-{i}.png'
    target=base/f'{name}.png'
    if src.exists():src.rename(target)
    im=Image.open(target)
    assert im.size==(6000,3375),im.size
    im.thumbnail((2000,1125))
    im.save(base/f'preview-{i}.png')
    print(name,Image.open(target).size)
print('slides',len(p.slides),'editable shapes',[len(s.shapes) for s in p.slides])
