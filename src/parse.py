import json
import html
import logging
from logging import getLogger
from os.path import abspath
import pandas
from collections import OrderedDict
import time
import re
import datetime
import sys
import os
import inspect

config_path = "config.yaml"

logger = getLogger(__name__)


class Content_Parser(object):
      
  @classmethod
  def __init__(cls):
    '''
    Initialize class
    '''
    cls.feed_dict = dict()
    cls.stories_dataframe = None

  def parse_stories(self, story_list):
    '''
    Parse stories froma pulled page 
    from each story exctract the following:
    each story will be a dict : {origin: , title, link, date , tags}
    '''
    
    story_object_list = list()
    for story in story_list:
      story_object = OrderedDict()
      try:
        story_object['origin'] = self.feed_dict[str(story['story_feed_id'])]
      except KeyError as e:
        print(f"KeyError: {e} - 'story_feed_id' not found in feed_dict")        
        print(f"Origin not found in feed_dict, extracting from URL")
        story_object['origin'] = self.extract_origin_from_url(story)

      story_object['title'] = story['story_title']
      if 'http' in story['id']:
        story_object['link'] = story['id']
      else:
            story_object['link'] =story['story_permalink']
      story_object['tags'] = story['story_tags']
      story_object['date'] = story['starred_date']
      
      story_object_list.append(story_object)
    print(f"'parse_stories' :: Total stories parsed: {len(story_object_list)}")
    return story_object_list
  
  def extract_origin_from_url(self, story):
        '''
        In case there is no specific origin the origin will be extraced from the link URL
        '''
        print("Extracting origin from URL")
        url = story['id']
        try:
          print(f"Extracting domain name from story ID: {story['id']}")
          domain_name = story['id'].split("//")[1].split("/")[0].split(".")[0].lower()
          print(f"Extracted domain name: {domain_name}")
        except IndexError:
          print(f"Failed to extract domain name from story ID: {story['id']}")
          print(f"Using permalink to extract domain name")
          domain_name = story['story_permalink'].split("//")[1].split("/")[0].split(".")[0].lower()
          print(f"Extracted domain name from permalink: {domain_name}")
        for feed_name in self.feed_dict.values():
              if domain_name == feed_name.lower():
                    return feed_name
        return 'Unkown'
  
  def remove_duplicates(self, full_list):
    '''
    Removes duplicate stories from the list
    '''
    pass
  
  def parse_feeds(self,feeds):
      '''
      Parsing Feeds matching ID and name
      '''
      for feed_id in feeds.keys():
          self.feed_dict[feed_id] = feeds[feed_id]['feed_title']
      return self.feed_dict
  
  def convert_to_dataframe(self, stories_list):
    '''
    Converts the list of stories (each story is a dict) to a dataframe object
    '''
    print(f"Converting stories list to DataFrame with {len(stories_list)} stories")
    self.stories_dataframe = pandas.DataFrame(stories_list)
    print(f"Stories DataFrame created with shape: {self.stories_dataframe.shape}")
    print(f"Stories DataFrame columns: {self.stories_dataframe.columns.tolist()}")
    print(f"Stories DataFrame head: {self.stories_dataframe.head()}")
    print(f"Stories DataFrame info: {self.stories_dataframe.info()}")
    print(f"Stories DataFrame: {self.stories_dataframe}")
    
    return self.stories_dataframe
  
  @staticmethod
  def validate_markdown_file(md_filepath):
    '''
    Validates if the markdown file exists and is readable
    '''
    if not os.path.exists(md_filepath):
        print(f"Error: Markdown file not found at '{md_filepath}'")
        return False
    try:
        print("\n--- Verifying content by reading the file from disk... ---")
        with open(md_filepath, 'r', encoding='utf-8') as f_verify:
            verified_content = f_verify.read()
        
        print("\n" + verified_content)
        print("----------------------------------------------------------\n")
    except Exception as e:
        print(f"Error reading markdown file: {e}")
        return False

  @staticmethod
  def normalize_tags(tags):
    if tags is None:
      return []
    try:
      if pandas.isna(tags):
        return []
    except (TypeError, ValueError):
      pass
    if isinstance(tags, str):
      if not tags.strip():
        return []
      return [tag.strip() for tag in tags.replace(";", ",").split(",") if tag.strip()]
    if isinstance(tags, (list, tuple, set, frozenset)):
      normalized = []
      for tag in tags:
        if tag is None:
          continue
        tag = str(tag).strip()
        if tag:
          normalized.append(tag)
      return list(dict.fromkeys(normalized))
    return [str(tags).strip()] if str(tags).strip() else []

  @staticmethod
  def build_graph_data(saved_stories_df=None):
    if saved_stories_df is None:
      return {"sankey": {"nodes": [], "links": []}, "network": {"nodes": [], "edges": []}}
    if not isinstance(saved_stories_df, pandas.DataFrame):
      raise TypeError("Expected pandas DataFrame for saved stories.")
    if "origin" not in saved_stories_df.columns:
      return {"sankey": {"nodes": [], "links": []}, "network": {"nodes": [], "edges": []}}

    origin_counts = {}
    origin_tags = {}
    origin_tag_counts = {}

    for _, row in saved_stories_df.iterrows():
      origin = str(row["origin"]).strip() if pandas.notna(row["origin"]) else ""
      if not origin:
        continue
      origin_counts[origin] = origin_counts.get(origin, 0) + 1
      tags = set(Content_Parser.normalize_tags(row["tags"] if "tags" in saved_stories_df.columns else None))
      origin_tags.setdefault(origin, set()).update(tags)
      for tag in tags:
        key = (origin, tag)
        origin_tag_counts[key] = origin_tag_counts.get(key, 0) + 1

    origin_names = sorted(origin_counts, key=lambda origin: (-origin_counts[origin], origin.casefold()))
    tags = sorted(
      {tag for origin in origin_names for tag in origin_tags.get(origin, set())},
      key=str.casefold,
    )
    sankey_nodes = [
      {"id": f"origin:{origin}", "name": origin, "type": "origin"}
      for origin in origin_names
    ] + [
      {"id": f"tag:{tag}", "name": tag, "type": "tag"}
      for tag in tags
    ]
    sankey_links = [
      {"source": f"origin:{origin}", "target": f"tag:{tag}", "value": count}
      for (origin, tag), count in sorted(
        origin_tag_counts.items(),
        key=lambda item: (-item[1], item[0][0].casefold(), item[0][1].casefold()),
      )
    ]

    network_nodes = [
      {"id": origin, "name": origin, "count": origin_counts[origin]}
      for origin in origin_names
    ]
    network_edges = []
    for index, origin_a in enumerate(origin_names):
      tags_a = origin_tags.get(origin_a, set())
      for origin_b in origin_names[index + 1:]:
        shared_count = len(tags_a.intersection(origin_tags.get(origin_b, set())))
        if shared_count:
          network_edges.append({"source": origin_a, "target": origin_b, "weight": shared_count})

    return {
      "sankey": {"nodes": sankey_nodes, "links": sankey_links},
      "network": {"nodes": network_nodes, "edges": network_edges},
    }

  @staticmethod
  def render_dashboard_html(template, delta_stories, total_stories, duplicate_stories, origin_distribution_df=None, saved_stories_df=None, updated_at=None):
    feeds = []
    if origin_distribution_df is not None:
        if not isinstance(origin_distribution_df, pandas.Series):
            raise TypeError("Expected pandas Series for origin distribution.")
        for origin, count in origin_distribution_df.items():
            count = int(count)
            if count < 0:
                raise ValueError("Feed story counts must not be negative.")
            feeds.append({"origin": str(origin), "count": count})
        feeds.sort(key=lambda feed: (-feed["count"], feed["origin"].casefold()))

    total_stories = int(total_stories)
    duplicate_stories = int(duplicate_stories)
    delta_stories = int(delta_stories)
    if total_stories < 0 or duplicate_stories < 0:
        raise ValueError("Total and duplicate story counts must not be negative.")

    updated = updated_at or datetime.datetime.now().astimezone()
    if isinstance(updated, datetime.datetime):
        updated_iso = updated.isoformat(timespec="seconds")
        updated_display = updated.strftime("%b %d, %Y at %H:%M %Z")
    else:
        updated_iso = str(updated)
        updated_display = str(updated)

    dashboard_data = {
        "delta": delta_stories,
        "total": total_stories,
        "duplicates": duplicate_stories,
        "updated": updated_iso,
        "feeds": feeds,
        "graphs": Content_Parser.build_graph_data(saved_stories_df),
    }
    serialized_data = json.dumps(dashboard_data, ensure_ascii=False, separators=(",", ":"))
    serialized_data = serialized_data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    rendered = template.replace("__DASHBOARD_DATA__", serialized_data)
    rendered = rendered.replace("__UPDATED_AT__", html.escape(updated_display))
    if "__DASHBOARD_DATA__" in rendered or "__UPDATED_AT__" in rendered:
        raise ValueError("Dashboard template contains an unresolved placeholder.")
    return rendered

  @staticmethod
  def update_html_dashboard(delta_stories, total_stories, duplicate_stories, origin_distribution_df=None, saved_stories_df=None):
    script_dir = os.path.dirname(os.path.abspath(__file__))
    parent_dir = os.path.dirname(script_dir)
    template_path = os.path.join(parent_dir, "templates", "dashboard.html")
    html_filepath = os.path.join(parent_dir, "index.html")
    with open(template_path, "r", encoding="utf-8") as template_file:
        template = template_file.read()
    rendered_html = Content_Parser.render_dashboard_html(
        template,
        delta_stories,
        total_stories,
        duplicate_stories,
        origin_distribution_df,
        saved_stories_df,
    )
    with open(html_filepath, "w", encoding="utf-8") as html_file:
        html_file.write(rendered_html)
    print(f"Successfully generated interactive dashboard at '{html_filepath}'.")
  
  @staticmethod
  def dataframe_to_csv(data_frame, filename_prefix, index_column=False):
    '''
    Converts a pandas Data frame structure to a CSV format to send as email
    temporary solution
    '''
    absolute_path =(os.path.dirname(os.path.abspath(inspect.getabsfile(inspect.currentframe())))).replace('src','output')
    file_name = os.path.join(absolute_path,filename_prefix + "_" + str(time.strftime('%Y%m%d%H%M%S')) + ".csv")
    try:
      csv_file = data_frame.to_csv(file_name, encoding='utf-8', index=index_column)
      if os.path.isfile(file_name):
        return csv_file
      else:
        print(f"Failed to generate file : {file_name}")
        return False
    except FileNotFoundError:
      print("Failed to convert to CSV.")
      return None

    
  @classmethod
  def teardown(cls):
    '''
    Best practice
    '''
    pass
