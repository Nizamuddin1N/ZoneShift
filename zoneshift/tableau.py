"""Package an aggregate Tableau workbook for desktop review."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
import xml.etree.ElementTree as ET
import pandas as pd


def package(out):
    book = ET.Element('workbook', {'version':'18.1','original-version':'18.1','source-platform':'win','xmlns:user':'http://www.tableausoftware.com/xml/user'})
    sources=ET.SubElement(book,'datasources')
    sheets=ET.SubElement(book,'worksheets')
    with ZipFile(out/'ZoneShift.twbx','w',ZIP_DEFLATED) as archive:
        for number,(title,file,dimension,measure) in enumerate([
            ('Observed pickup change by zone (%)','zone_effects.csv','Zone','observed_pct_change'),
            ('Observed drop-off change by zone (%)','dropoffs.csv','Zone','observed_pct_change'),
            ('Adjusted estimates by comparison group (%)','robustness_results.csv','specification','percent_change')]):
            data=pd.read_csv(out/file)[[dimension,measure]].dropna()
            archive.writestr('Data/'+file,data.to_csv(index=False))
            key='source'+str(number)
            ds=ET.SubElement(sources,'datasource',name=key,caption=title,version='18.1',inline='true')
            conn=ET.SubElement(ds,'connection',{'class':'textscan','directory':'Data','filename':file,'separator':',','header':'yes','text-qualifier':'"','charset':'utf-8'})
            rel=ET.SubElement(conn,'relation',name=file,table='['+file+']',type='table')
            cols=ET.SubElement(rel,'columns',header='yes',separator=',')
            sheet=ET.SubElement(sheets,'worksheet',name=title)
            tab=ET.SubElement(sheet,'table')
            view=ET.SubElement(tab,'view')
            ET.SubElement(ET.SubElement(view,'datasources'),'datasource',name=key,caption=title)
            dep=ET.SubElement(view,'datasource-dependencies',datasource=key)
            for i,(field,dtype,role,kind) in enumerate([(dimension,'string','dimension','nominal'),(measure,'real','measure','quantitative')]):
                ET.SubElement(cols,'column',name=field,datatype=dtype,ordinal=str(i))
                for parent in [ds,dep]:
                    ET.SubElement(parent,'column',name=f'[{field}]',datatype=dtype,role=role,type=kind)
            x=f'[sum:{measure}:qk]'
            y=f'[none:{dimension}:nk]'
            for field,ref,op,kind in [(dimension,y,'None','nominal'),(measure,x,'Sum','quantitative')]:
                ET.SubElement(dep,'column-instance',column=f'[{field}]',derivation=op,name=ref,type=kind,pivot='key')
            ET.SubElement(view,'aggregation',value='true')
            pane=ET.SubElement(ET.SubElement(tab,'panes'),'pane')
            ET.SubElement(pane,'mark',{'class':'Bar'})
            ET.SubElement(tab,'rows').text=f'[{key}].{y}'
            ET.SubElement(tab,'cols').text=f'[{key}].{x}'
        archive.writestr('ZoneShift.twb',ET.tostring(book,encoding='utf-8',xml_declaration=True))
        archive.write(out/'zone_map.png','Data/zone_map.png')


if __name__=='__main__':
    package(Path('output'))
